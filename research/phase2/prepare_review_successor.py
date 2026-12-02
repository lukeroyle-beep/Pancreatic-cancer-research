#!/usr/bin/env python3
"""Prepare a fresh review successor, preserving all scientific custody.

The default is read-only. --prepare stops the exactly owned v4 timer, records a
transfer pause, and copies its ledgers/evidence to a fresh frozen revision. It
never releases a pause, calls a model, dispatches a job or installs a schedule.
"""
import argparse
from contextlib import closing, nullcontext, contextmanager, ExitStack
import importlib.util
import fcntl
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "phase2"))
from pdac import runner, standing, review_upgrade
from pdac.common import atomic, digest, key_for, read

SPEC = importlib.util.spec_from_file_location("review_upgrade_custody", Path(__file__).with_name("prepare_v2_successor.py"))
legacy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(legacy)
# v4 already carries immutable predecessor receipt copies; preserve that tree too.
legacy.custody.EVIDENCE_DIRS += ("recovery-predecessor", "review-predecessor", "reviews")


def _manifest(root):
    """Preserve model receipts after real failed turns, without rewriting counts."""
    result = {}
    for name in legacy.custody.EVIDENCE_FILES:
        path = root / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("unsafe evidence file")
        if path.is_file(): result[name] = digest(path)
    model = read(root / "model-status.json")
    if type(model.get("model_calls")) is not int or model["model_calls"] < 0:
        raise ValueError("retained model accounting missing")
    for name in legacy.custody.EVIDENCE_DIRS:
        folder = root / name
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise ValueError("unsafe evidence directory")
        if not folder.is_dir(): continue
        for path in sorted(folder.rglob("*")):
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise ValueError("unsafe evidence tree")
            if path.is_file() and not (name == "admissions" and path == folder / ".lock"):
                result[path.relative_to(root).as_posix()] = digest(path)
    return result


legacy.custody.tree_manifest = _manifest


def _recovery_plan(old, cfg, authorization):
    previous = review_upgrade.validate_inheritance(old)
    if review_upgrade.blocked_reason(old):
        raise ValueError("previous scientific transfer was not released")
    if type(authorization) is not str or len(authorization.strip()) < 20:
        raise ValueError("explicit bounded recovery authorization required")
    failed = review_upgrade.failed_review(old)
    if previous["kind"] == review_upgrade.RECOVERY_KIND:
        authority = previous["recovery_authorization"]
        if authorization != authority["attestation"]:
            raise ValueError("recovery authorization cannot reset")
        with legacy.copied_database(old / "programme.sqlite3") as db:
            attempt = db.execute("SELECT purpose,authorization_id FROM research_review_attempts WHERE id=?", (failed["attempt_id"],)).fetchone()
            count = db.execute("SELECT count(*) FROM research_review_attempts WHERE purpose='commissioning_recovery' AND authorization_id=?", (authority["authorization_id"],)).fetchone()[0]
        if tuple(attempt) != ("commissioning_recovery", authority["authorization_id"]) or count >= review_upgrade.RECOVERY_LIMIT:
            raise ValueError("bounded recovery authorization exhausted or unbound")
    else:
        if cfg["source_revision"] != review_upgrade.FAILED_REVIEW_REVISION:
            raise ValueError("only exact failed v5 may start recovery")
        with legacy.copied_database(old / "programme.sqlite3") as db:
            if db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='production'").fetchone()[0] != 1:
                raise ValueError("initial failed pilot custody is not singular")
        authority = {"schema_version": 1, "authorized_by": "Luke", "attestation": authorization,
                     "failed_runtime_config_sha256": digest(old / "config.json"),
                     "failed_review_id": failed["review_id"], "failed_attempt_id": failed["attempt_id"],
                     "maximum_recovery_dispatches": review_upgrade.RECOVERY_LIMIT}
        authority["authorization_id"] = key_for(authority)
    return {"kind": review_upgrade.RECOVERY_KIND, "failed_review": failed,
            "recovery_authorization": authority, "retained_holds": previous["retained_holds"],
            "scientific_runtime": previous.get("scientific_runtime", previous["old_runtime"]),
            "scientific_commissioning_sha256": review_upgrade.scientific_hash(previous)}


def _jobs(root):
    with legacy.copied_database(root / "jobs.sqlite3") as db:
        state = dict(db.execute("SELECT key,value FROM settings"))
        if db.execute("SELECT 1 FROM attempts WHERE ended IS NULL").fetchone() or db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone():
            raise ValueError("unfinished worker cannot transfer")
        jobs = db.execute("SELECT * FROM jobs ORDER BY key").fetchall()
        attempts = db.execute("SELECT * FROM attempts ORDER BY id").fetchall()
        for key, spec_json, status, output_hash in db.execute("SELECT key,spec,state,output_hash FROM jobs"):
            spec = json.loads(spec_json)
            if key_for(spec) != key or spec.get("action") != "source_qualification_v1":
                raise ValueError("only retained locked metadata jobs may transfer")
            manifest = root / "admissions" / (spec["scientific_key"] + ".json")
            if manifest.is_symlink() or key_for(read(manifest)) != spec["manifest_sha256"]:
                raise ValueError("old assignment custody changed")
            if status == "verified" and not standing.current_output(root, key, output_hash):
                raise ValueError("old verified output changed")
        return {"settings": state, "jobs_and_attempts_sha256": key_for([jobs, attempts]),
                "states": dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state")),
                "attempts": len(attempts)}


def _holds(old, cfg):
    roots, cursor = [], old
    while (cursor / "preparation.json").is_file():
        cursor = Path(read(cursor / "preparation.json")["old_runtime"])
        if cursor in roots or cursor == old or not cursor.is_absolute() or cursor.resolve() != cursor:
            raise ValueError("invalid historical worker chain")
        roots.append(cursor)
        if len(roots) > 2: raise ValueError("unexpected prior worker chain")
    roots.append(Path(cfg["predecessor"]))
    result = []
    for root in roots:
        for name in ("config.json", "preparation.json", "commissioning.json", "cutover.json", "pause-release.json"):
            path = root / name
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("unsafe historical marker")
        with legacy.copied_database(root / "jobs.sqlite3") as db:
            state = dict(db.execute("SELECT key,value FROM settings"))
            if state.get("paused") != "1": raise ValueError("historical worker must remain paused")
            result.append({"root": str(root), "config_sha256": digest(root / "config.json"),
                           "settings": state, "jobs_sha256": legacy.custody.logical_digest(db),
                           "files_sha256": {name: digest(root / name) for name in
                               ("config.json", "preparation.json", "commissioning.json", "cutover.json", "pause-release.json")
                               if (root / name).is_file() and not (root / name).is_symlink()}})
    if len(result) != 3 or {r["settings"].get("pause_reason") for r in result} != {"operator_pause", "postflight_health", "commissioning_failed"}:
        raise ValueError("all original scientific and operator holds required")
    return result


@contextmanager
def _dispatcher_lock(root, *, create=False, allow_missing=False):
    """Acquire an existing inode, or initialize only during guarded preparation."""
    path = root / "dispatcher.lock"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("unsafe dispatcher lock")
    if not path.exists() and not create:
        if not allow_missing: raise ValueError("missing dispatcher lock")
        yield {"created": False, "missing": True}
        return
    created = False
    if create:
        try:
            descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            created = True
        except FileExistsError:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    else:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        owned, current = os.fstat(descriptor), path.lstat()
        if not stat.S_ISREG(owned.st_mode) or (owned.st_dev, owned.st_ino) != (current.st_dev, current.st_ino):
            raise ValueError("dispatcher lock identity changed")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("active consumer holds dispatcher lock") from error
        yield {"created": created, "missing": False}
    finally:
        os.close(descriptor)


def _dispatcher_state(old, before, recovery, live, saved):
    path = old / "dispatcher.lock"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("unsafe dispatcher lock")
    if path.exists(): return "existing"
    if (not recovery or live != "absent" or saved is not None
            or before["jobs_and_attempts_sha256"] != read(old / "review-preparation.json")["old_jobs"]["jobs_and_attempts_sha256"]):
        raise ValueError("missing dispatcher lock requires an unscheduled review-only successor")
    return "missing_never_dispatched"


def inspect(old, new, source, expected, recovery_authorization=None):
    old, new, source = [Path(p).absolute() for p in (old, new, source)]
    if any(p.resolve() != p for p in (old, new, source)) or new.exists() or old in new.parents or new in old.parents or source in new.parents:
        raise ValueError("fresh separate canonical runtime required")
    legacy.source_identity(source, expected)
    cfg = runner.verify_snapshot(old)
    recovering = (old / "review-preparation.json").exists()
    if (cfg.get("mode") != "real" or cfg.get("successor") != "standing-v1"
            or (not recovering and cfg.get("source_revision") != review_upgrade.OLD_REVISION)
            or cfg.get("source_revision") == expected):
        raise ValueError("exact accepted v4 or failed review successor with a new revision required")
    before = _jobs(old)
    if (before["settings"].get("paused") != "0" or before["settings"].get("pause_reason") != ""
            or before["settings"].get("released") != "1" or before["settings"].get("pilot_verified") != "1"):
        raise ValueError("active accepted worker required; never dispose of an existing hold")
    from pdac import commissioning
    if commissioning.blocked_reason(old): raise ValueError("scientific commissioning is not accepted")
    recovery = _recovery_plan(old, cfg, recovery_authorization) if recovering else {}
    if not recovering:
        accepted = read(old / "commissioning.json")
        if accepted.get("source_revision") != review_upgrade.OLD_REVISION or accepted.get("status") != "accepted_paused":
            raise ValueError("exact accepted v4 commissioning required")
        if recovery_authorization is not None: raise ValueError("recovery requires a failed review predecessor")
    scientific = {}
    for name in review_upgrade.SCIENTIFIC_FILES:
        scientific[name] = digest(old / "snapshot" / name)
        if scientific[name] != digest(source / name):
            raise ValueError("review transfer may not change scientific protocols or executables")
    args = standing.schedule_arguments(old)
    saved = standing.load_schedule(standing.schedule_path(standing.LABEL), standing.LABEL, args)
    live = standing.launch_state(standing.LABEL, args)
    if live not in {"owned", "absent"} or (live == "owned" and saved is None):
        raise ValueError("unknown scheduler ownership")
    with legacy.existing_lock(Path(cfg["predecessor"]) / "dispatcher.lock"):
        original = legacy.original_custody(old, cfg)
    with legacy.copied_database(old / "programme.sqlite3") as db:
        if db.execute("SELECT 1 FROM cycles WHERE finished IS NULL").fetchone():
            raise ValueError("unfinished discovery cycle cannot transfer")
        programme_hash = legacy.custody.logical_digest(db)
    history_names = (("config.json", "predecessor.json", "review-preparation.json", "review-upgrade-release.json", "review-transport-commissioning.json")
                     if recovering else ("config.json", "predecessor.json", "preparation.json", "commissioning.json", "cutover.json"))
    return {"schema_version": 1, "kind": "review-successor-v1", "status": "plan_only",
            "old_runtime": str(old), "old_revision": cfg["source_revision"],
            "old_config_sha256": digest(old / "config.json"), "old_settings_before": before["settings"],
            "old_jobs": before, "old_programme_sha256": programme_hash,
            "new_runtime": str(new), "new_revision": expected,
            "original_custody": original, "retained_holds": recovery.get("retained_holds") if recovering else _holds(old, cfg),
            "scientific_files": scientific, "scientific_protocol_changed": False,
            "history_files": {name: digest(review_upgrade._file(old, name)) for name in history_names},
            "preserved_files": legacy.custody.tree_manifest(old),
            "schedule_state": live, "saved_schedule": saved,
            "dispatcher_lock_state": _dispatcher_state(old, before, recovering, live, saved),
            "new_attempts": 0, "model_calls": 0, **recovery}


def prepare(old, new, source, expected, mutate=False, recovery_authorization=None):
    old, new, source = [Path(p).absolute() for p in (old, new, source)]
    inspect(old, new, source, expected, recovery_authorization)
    if not mutate:
        with legacy.existing_lock(old / "cycle.lock"), _dispatcher_lock(old, allow_missing=True):
            return inspect(old, new, source, expected, recovery_authorization)
    with standing.lifecycle_lock(), legacy.existing_lock(old / "cycle.lock"), (legacy.existing_lock(old / "review.lock") if (old / "review-preparation.json").exists() else nullcontext()), ExitStack() as locks:
        plan = inspect(old, new, source, expected, recovery_authorization)
        # inspect() already takes the shared predecessor lock itself. Acquire it
        # here only after inspection, for explicit lock-only initialization; then
        # release it before runner.initialize() takes that shared lock again.
        with legacy.existing_lock(Path(plan["original_custody"]["root"]) / "dispatcher.lock"):
            held = locks.enter_context(_dispatcher_lock(old, create=plan["dispatcher_lock_state"] == "missing_never_dispatched"))
        plan["dispatcher_lock_initialized"] = held["created"]
        args = standing.schedule_arguments(old)
        schedule = standing.schedule_path(standing.LABEL)
        if plan["schedule_state"] == "owned":
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{standing.LABEL}"], check=True, capture_output=True, timeout=15)
        if standing.launch_state(standing.LABEL, args) != "absent":
            raise ValueError("old timer did not stop")
        if standing.load_schedule(schedule, standing.LABEL, args) != plan["saved_schedule"]:
            raise ValueError("owned schedule changed while stopping")
        if plan["saved_schedule"] is not None: schedule.unlink()
        # This is an upgrade pause of a previously unpaused worker. Existing holds
        # are rejected above and the complete pre-transfer settings are retained.
        runner.pause(old, review_upgrade.TRANSFER_PAUSE)
        quiet = _jobs(old)
        if quiet["jobs_and_attempts_sha256"] != plan["old_jobs"]["jobs_and_attempts_sha256"]:
            raise ValueError("worker custody changed during stop")
        with legacy.copied_database(old / "programme.sqlite3") as db:
            if legacy.custody.logical_digest(db) != plan["old_programme_sha256"]:
                raise ValueError("discovery changed during stop")
        plan["preserved_files"] = legacy.custody.tree_manifest(old)
        plan["old_databases"] = {}
        for name in ("jobs.sqlite3", "programme.sqlite3"):
            with legacy.copied_database(old / name) as db:
                plan["old_databases"][name] = legacy.custody.logical_digest(db)
        runner.initialize(new, source, "real", Path(plan["original_custody"]["root"]))
        atomic(new / "review-preparation.json", {"status": "preparation_incomplete", "old_runtime": str(old), "new_runtime": str(new)})
        legacy.custody.copy_evidence(old, new, plan["preserved_files"])
        history = new / "review-predecessor" / plan["old_config_sha256"]
        history.mkdir(parents=True)
        for name, expected_hash in plan["history_files"].items():
            target = history / name
            with target.open("xb") as out: out.write((old / name).read_bytes())
            if digest(target) != expected_hash: raise ValueError("history changed during copy")
        for name, expected_hash in plan["old_databases"].items():
            legacy.custody.clone_database(old / name, new / name, expected_hash)
        plan.update(status="prepared_paused", new_config_sha256=digest(new / "config.json"),
                    schedule_absent=True, review_pilot_authorized=False)
        plan.pop("saved_schedule")
        atomic(new / "review-preparation.json", plan)
        review_upgrade.validate_inheritance(new)
        if standing.launch_state(standing.LABEL, args) != "absent":
            raise ValueError("consumer appeared during preparation")
        return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("old-root", "new-root", "source-phase2"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--recovery-authorization", help="Exact explicit bounded recovery attestation; retained across descendants")
    args = parser.parse_args()
    print(json.dumps(prepare(args.old_root, args.new_root, args.source_phase2, args.expected_revision, args.prepare, args.recovery_authorization), indent=2, sort_keys=True))


if __name__ == "__main__": main()
