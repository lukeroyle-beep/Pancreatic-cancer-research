#!/usr/bin/env python3
"""Clone the paused standing-v1 pilot into a fresh exact-revision successor."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "phase2"))

from pdac import runner, standing
from pdac.common import atomic, digest, key_for, read

OLD_REVISION = "3e1e2b432508ca58e9fcd42cc28d7cad44a16ef9"
EVIDENCE_DIRS = (
    "inputs", "results", "admissions", "checkpoints", "logs", "health",
    "batches", "cycles", "discovery", "methods-watch", "digests",
)
EVIDENCE_FILES = ("model-status.json", "pause-release.json")


def readonly(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or unsafe database {path.name}")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)


def integrity(db):
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("database quick check failed")


def logical_digest(db):
    checksum = sha256()
    for line in db.iterdump():
        checksum.update(line.encode())
        checksum.update(b"\n")
    return checksum.hexdigest()


def check_jobs(root, db):
    settings = dict(db.execute("SELECT key,value FROM settings"))
    if settings.get("paused") != "1" or settings.get("released") not in ("0", "1"):
        raise ValueError("old successor must have recorded a pause and release state")
    if settings["released"] == "1" and not (root / "pause-release.json").is_file():
        raise ValueError("recorded release has no attestation")
    if db.execute("SELECT 1 FROM attempts WHERE ended IS NULL").fetchone():
        raise ValueError("old successor has a running or unreconciled attempt")
    counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
    if counts.get("running", 0):
        raise ValueError("old successor has running jobs")
    custody = {}
    for key, spec_json, state, output_hash in db.execute("SELECT key,spec,state,output_hash FROM jobs ORDER BY key"):
        spec = json.loads(spec_json)
        if key_for(spec) != key:
            raise ValueError("old successor job specification hash mismatch")
        key_text = spec.get("scientific_key")
        if not isinstance(key_text, str) or len(key_text) != 64 or any(c not in "0123456789abcdef" for c in key_text):
            raise ValueError("old successor job is not a locked standing assignment")
        lock = root / "admissions" / (key_text + ".json")
        if lock.is_symlink() or not lock.is_file() or key_for(read(lock)) != spec["manifest_sha256"]:
            raise ValueError("old successor assignment custody mismatch")
        custody[key_text] = digest(lock)
        if state == "verified" and not standing.current_output(root, key, output_hash):
            raise ValueError("old successor verified output custody mismatch")
    return {
        "states": counts, "attempts": db.execute("SELECT count(*) FROM attempts").fetchone()[0],
        "settings_paused": settings["paused"], "settings_released": settings["released"],
        "assignment_manifest_sha256": custody,
    }


def tree_manifest(root):
    result = {}
    for name in EVIDENCE_FILES:
        path = root / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"unsafe evidence path {name}")
        if path.is_file():
            result[name] = digest(path)
    if "model-status.json" not in result or read(root / "model-status.json").get("model_calls") != 0:
        raise ValueError("old model lane receipt is missing or reports attempted turns")
    for name in EVIDENCE_DIRS:
        folder = root / name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise ValueError(f"unsafe evidence directory {name}")
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise ValueError("evidence tree contains a link or special file")
            if path.is_file() and not (name == "admissions" and path == folder / ".lock"):
                result[path.relative_to(root).as_posix()] = digest(path)
    return result


def copy_evidence(old, new, expected):
    for directory in EVIDENCE_DIRS:
        if (old / directory).is_dir():
            (new / directory).mkdir(exist_ok=True)
    for relative in expected:
        previous, target = old / relative, new / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if relative != "model-status.json" and target.exists():
            raise ValueError("new runtime evidence exists before clone")
        shutil.copy2(previous, target, follow_symlinks=False)
    if tree_manifest(new) != expected:
        raise ValueError("copied evidence digest mismatch")


def clone_database(old, new, expected):
    with closing(readonly(old)) as origin, closing(sqlite3.connect(new, timeout=5)) as destination:
        if logical_digest(origin) != expected:
            raise ValueError("old database changed before backup")
        origin.backup(destination)
        integrity(destination)
        if logical_digest(destination) != expected:
            raise ValueError("SQLite clone differs from source")
    return digest(new)


def check_search_custody(db):
    """The corrected provider sort can only resume this pilot before page one."""
    for table in ("searches", "search_windows"):
        if db.execute(f"SELECT 1 FROM {table} WHERE cursor IS NOT NULL AND cursor <> '*'").fetchone():
            raise ValueError("old pilot contains a noninitial search cursor incompatible with the corrected sort")
    if db.execute("SELECT 1 FROM search_pages").fetchone():
        raise ValueError("old pilot contains recorded search pages incompatible with the corrected sort")


def reset_discovery(root):
    path = root / "programme.sqlite3"
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        old_setting = db.execute("SELECT value FROM settings WHERE key='next_discovery'").fetchone()
        old_searches = db.execute("SELECT key,next_due FROM searches ORDER BY key").fetchall()
        db.execute("""INSERT INTO settings(key,value) VALUES('next_discovery','0')
                      ON CONFLICT(key) DO UPDATE SET value='0'""")
        db.execute("UPDATE searches SET next_due=0")
    with closing(readonly(path)) as db:
        integrity(db)
        return {
            "next_discovery_before": old_setting[0] if old_setting else None,
            "search_due_before": [list(row) for row in old_searches],
            "new_due": 0,
            "purpose": "Retry corrected search after confirming the old pilot had only initial or empty cursors and no recorded pages",
            "logical_sha256_after": logical_digest(db),
        }


def migrate(old, new, source):
    old, new, source = old.resolve(), new.resolve(), source.resolve()
    if new.exists() or old == new or old in new.parents or source in new.parents or new in old.parents:
        raise ValueError("target must be a fresh runtime outside the source and pilot")
    if any(not (old / name).is_file() or (old / name).is_symlink() for name in ("cycle.lock", "dispatcher.lock")):
        raise ValueError("old successor lock files unavailable")
    source_revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, check=True,
                                     capture_output=True, text=True).stdout.strip()
    if source_revision == OLD_REVISION:
        raise ValueError("new source must supersede the pilot revision")
    scheduled_args = [str(old / "control"), "scheduled-cycle"]
    with standing.lifecycle_lock(), runner.exclusive(old / "cycle.lock") as cycle:
        if cycle is None:
            raise ValueError("old successor cycle is active")
        with runner.exclusive(old / "dispatcher.lock") as worker:
            if worker is None:
                raise ValueError("old successor dispatcher is active")
            if (standing.launch_state(standing.LABEL, scheduled_args) != "absent"
                    or standing.load_schedule(standing.schedule_path(standing.LABEL), standing.LABEL,
                                              scheduled_args) is not None):
                raise ValueError("standing launch agent must be confirmed absent and have no pending plist")
            old_config_hash = digest(old / "config.json")
            old_cfg = runner.verify_snapshot(old)
            if (old_cfg["source_revision"] != OLD_REVISION or old_cfg["mode"] != "real"
                    or old_cfg.get("successor") != "standing-v1"):
                raise ValueError("old runtime is not the reviewed standing-v1 pilot")
            predecessor = standing.check_predecessor(old)
            expected_predecessor = digest(old / "predecessor.json")
            data = tree_manifest(old)
            databases = {}
            for name in ("jobs.sqlite3", "programme.sqlite3"):
                with closing(readonly(old / name)) as db:
                    integrity(db)
                    databases[name] = {"logical_sha256": logical_digest(db), "old_file_sha256": digest(old / name)}
                    if name == "jobs.sqlite3":
                        jobs = check_jobs(old, db)
                    else:
                        check_search_custody(db)

            runner.initialize(new, source, "real", predecessor)
            cfg = runner.verify_snapshot(new)
            if (cfg["source_revision"] != source_revision or cfg["predecessor"] != str(predecessor)
                    or cfg["predecessor_sha256"] != expected_predecessor
                    or digest(new / "predecessor.json") != expected_predecessor):
                raise ValueError("new runtime snapshot or original rollback identity mismatch")
            with closing(readonly(new / "jobs.sqlite3")) as db:
                if db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] or db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]:
                    raise ValueError("new runtime was not empty before clone")
            copy_evidence(old, new, data)
            for name, entry in databases.items():
                entry["new_clone_file_sha256"] = clone_database(old / name, new / name, entry["logical_sha256"])

            discovery_due = reset_discovery(new)
            with closing(readonly(new / "jobs.sqlite3")) as db:
                if check_jobs(new, db) != jobs:
                    raise ValueError("new runtime job/attempt/manifest custody mismatch")
                if logical_digest(db) != databases["jobs.sqlite3"]["logical_sha256"]:
                    raise ValueError("new job ledger differs after clone")
            for name, entry in databases.items():
                entry["new_final_file_sha256"] = digest(new / name)
                with closing(readonly(old / name)) as db:
                    if logical_digest(db) != entry["logical_sha256"] or digest(old / name) != entry["old_file_sha256"]:
                        raise ValueError("old database changed during clone")
            if digest(old / "config.json") != old_config_hash or digest(old / "predecessor.json") != expected_predecessor:
                raise ValueError("old control or rollback evidence changed during clone")
            if tree_manifest(old) != data or tree_manifest(new) != data:
                raise ValueError("evidence changed during clone")
            if standing.launch_state(standing.LABEL, scheduled_args) != "absent":
                raise ValueError("standing schedule changed during clone")
            receipt = {
                "schema_version": 1, "recorded_utc": datetime.now(timezone.utc).isoformat(),
                "old_runtime": str(old), "old_revision": old_cfg["source_revision"],
                "new_runtime": str(new), "new_revision": cfg["source_revision"],
                "old_snapshot_sha256": key_for(old_cfg["snapshot_sha256"]),
                "new_snapshot_sha256": key_for(cfg["snapshot_sha256"]),
                "old_config_sha256": old_config_hash, "new_config_sha256": digest(new / "config.json"),
                "rollback_runtime": str(predecessor), "predecessor_sha256": expected_predecessor,
                "jobs": jobs, "databases": databases, "copied_evidence_sha256": data,
                "discovery_retry": discovery_due, "old_paused": True, "new_paused": True,
                "standing_schedule_absent": True, "new_attempts": 0, "model_calls": 0,
            }
            atomic(new / "migration.json", receipt)
            return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-root", required=True, type=Path)
    parser.add_argument("--new-root", required=True, type=Path)
    parser.add_argument("--source-phase2", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(migrate(args.old_root, args.new_root, args.source_phase2), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
