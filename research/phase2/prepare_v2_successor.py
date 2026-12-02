#!/usr/bin/env python3
"""Plan or prepare a paused v2 successor; never release, dispatch or schedule it.

Default is read-only. --prepare is an explicit host mutation: quiesce the exact
owned v2 service and copy custody to a fresh paused runtime. It is not a
commissioning disposition. Historical custody primitives are reused unchanged;
the v1 migration, cursor reset and legacy rollback entrypoints are never called.
"""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "phase2"))
from pdac import runner, standing
from pdac.common import atomic, digest, key_for, read

SPEC = importlib.util.spec_from_file_location(
    "v2_custody_primitives", Path(__file__).parent / "evidence/standing-20261129/migrate_successor.py")
custody = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(custody)
# Preserve raw submission receipts as well as the historical custody inventory.
custody.EVIDENCE_DIRS = custody.EVIDENCE_DIRS + ("submissions",)
OLD_REVISION = "a1bc9e75c700ae739d15b514d2781159582767c9"
RECOVERY_REVISION = "571c8975be95801bdab2b27b7d1e8f82a7ce2bea"


@contextmanager
def existing_lock(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or unsafe existing lock")
    with path.open("r") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("active consumer holds lock") from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def copied_database(path):
    """Stable DB/WAL copy avoids even SQLite shared-memory writes in the source."""
    candidates = (path, Path(str(path) + "-wal"))
    paths = [p for p in candidates if p.exists()]
    if path not in paths or any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("unsafe source database")
    before = {str(p): digest(p) for p in paths}
    with tempfile.TemporaryDirectory(prefix="pdac-v2-plan-") as scratch:
        target = Path(scratch) / path.name
        for p in paths:
            shutil.copyfile(p, Path(scratch) / p.name)
        if before != {str(p): digest(p) for p in candidates if p.exists()}:
            raise ValueError("database changed during read-only copy")
        with closing(custody.readonly(target)) as db:
            db.execute("PRAGMA query_only=ON")
            custody.integrity(db)
            yield db


def source_identity(source, expected):
    if not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise ValueError("expected revision must be an exact commit")
    actual = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, check=True,
                            capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=source, check=True,
                           capture_output=True, text=True).stdout.strip()
    if actual != expected or actual == OLD_REVISION or dirty:
        raise ValueError("new source must be clean and match the reviewed revision")
    return actual


def original_custody(old, cfg):
    history_path = old / "predecessor.json"
    if digest(history_path) != cfg["predecessor_sha256"]:
        raise ValueError("predecessor history changed")
    history = read(history_path)
    original = Path(cfg["predecessor"])
    if original != Path(history["root"]) or digest(original / "config.json") != history["config_sha256"]:
        raise ValueError("original predecessor identity changed")
    standing.predecessor_snapshot(original, read(original / "config.json"))
    schedule = standing.schedule_path(runner.LABEL)
    if (schedule.exists() or schedule.is_symlink()
            or standing.launch_state(runner.LABEL, [str(original / "control"), "dispatch"]) != "absent"):
        raise ValueError("original predecessor schedule must remain absent")
    with copied_database(original / "jobs.sqlite3") as db:
        settings = dict(db.execute("SELECT key,value FROM settings"))
        if settings.get("paused") != "1" or settings.get("pause_reason") != "operator_pause":
            raise ValueError("original predecessor operator pause must be retained")
        if db.execute("SELECT 1 FROM attempts WHERE ended IS NULL").fetchone():
            raise ValueError("original predecessor has unfinished attempt")
        rows = db.execute("SELECT key,stream,state,attempts,output_hash FROM jobs ORDER BY key").fetchall()
        expected = sorted((j["key"],j["stream"],j["state"],j["attempts"],j["output_hash"]) for j in history["jobs"])
        if rows != expected:
            raise ValueError("original predecessor job custody changed")
        history_jobs = {job["key"]: job for job in history["jobs"]}
        for key, stream, spec_text in db.execute("SELECT key,stream,spec FROM jobs"):
            spec = json.loads(spec_text)
            recorded = history_jobs[key]
            if (key_for(spec) != key or spec.get("stream") != stream
                    or recorded["spec_sha256"] != key
                    or recorded["action"] != spec.get("action")
                    or recorded["input_sha256"] != spec.get("input_sha256")):
                raise ValueError("original predecessor specification custody changed")
        for key, stream, state, attempts, output_hash in rows:
            if state in ("queued", "running"):
                raise ValueError("original predecessor has unfinished job")
            if state == "verified" and not standing.current_output(original, key, output_hash):
                raise ValueError("original predecessor result custody changed")
        rna = [r for r in rows if r[1] == "PCR-005" and r[2] == "verified"]
        if len(rna) != 1 or rna[0][3] != 1:
            raise ValueError("original RNA result must remain verified at one attempt")
        logical = custody.logical_digest(db)
    return {"root": str(original), "config_sha256": digest(original / "config.json"),
            "pause_settings": settings, "jobs_logical_sha256": logical,
            "history_sha256": digest(history_path)}


def recovery_custody(old, cfg):
    """Bind the stopped provider-partial v3; never reinterpret a true hold."""
    from pdac.commissioning_coverage import coverage_acceptable

    for relative in ("config.json", "predecessor.json", "preparation.json", "commissioning.json", "cycles/152.json"):
        path = old / relative
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing or unsafe recovery history")
    previous = read(old / "preparation.json")
    failed = read(old / "commissioning.json")
    cycle = read(old / "cycles/152.json")
    if (previous.get("status") != "prepared_paused"
            or previous.get("new_runtime") != str(old)
            or previous.get("new_revision") != RECOVERY_REVISION
            or previous.get("new_config_sha256") != digest(old / "config.json")
            or previous.get("old_revision") != OLD_REVISION
            or previous.get("both_schedules_absent") is not True
            or failed.get("preparation_sha256") != digest(old / "preparation.json")
            or failed.get("disposition_sha256") != key_for(failed.get("disposition"))
            or failed.get("source_revision") != RECOVERY_REVISION
            or failed.get("status") != "failed_paused" or "failure_class" in failed
            or failed.get("original_hold") != previous.get("old_pause_settings")
            or failed.get("attempts_before") != 102
            or failed.get("cycle") != cycle
            or cycle.get("cycle_id") != 152 or cycle.get("trigger") != "commissioning"
            or cycle.get("source_revision") != RECOVERY_REVISION
            or cycle.get("status") != "partial" or not coverage_acceptable(cycle)
            or failed.get("model_calls") != 0 or failed.get("additional_spend_gbp") != 0):
        raise ValueError("not the reviewed provider-partial recovery")
    disposition = failed["disposition"]
    expected_disposition = {"schema_version": 1, "decision": "approve_one_diagnostic_commissioning",
                            "authorized_by": "Luke", "new_revision": RECOVERY_REVISION,
                            "new_runtime": str(old), "new_config_sha256": digest(old / "config.json"),
                            "old_runtime": previous["old_runtime"], "old_revision": OLD_REVISION,
                            "old_config_sha256": previous["old_config_sha256"],
                            "old_pause_settings_sha256": key_for(previous["old_pause_settings"]),
                            "preparation_sha256": digest(old / "preparation.json")}
    if (any(disposition.get(k) != value for k, value in expected_disposition.items())
            or type(disposition.get("attestation")) is not str or len(disposition["attestation"].strip()) < 20):
        raise ValueError("historical disposition identity changed")
    stops = failed.get("stop_attempts", [])
    if (len(stops) != 1 or stops[0].get("stage") != "complete"
            or stops[0].get("quiescent") is not True
            or stops[0].get("schedule_absent") is not True or "failure_class" in stops[0]):
        raise ValueError("recovery requires the retained quiescent stop")
    selected = failed.get("selected_job", {})
    spec, key = selected.get("spec", {}), selected.get("key")
    worker = cycle.get("worker", {})
    if (key_for(spec) != key or selected.get("spec_sha256") != key
            or spec.get("action") != "source_qualification_v1"
            or not spec.get("protocol", "").startswith("source-qualification-v1:")
            or worker.get("key") != key or worker.get("status") != "verified"
            or worker.get("post_health") is not True):
        raise ValueError("recovery selected qualification changed")
    with copied_database(old / "jobs.sqlite3") as db:
        state = dict(db.execute("SELECT key,value FROM settings"))
        if state != {"paused": "1", "pause_reason": "commissioning_failed", "released": "1", "pilot_verified": "1"}:
            raise ValueError("recovery cannot dispose of a health or operator hold")
        if (dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state")) != {"verified": 103, "queued": 1}
                or db.execute("SELECT count(*) FROM attempts").fetchone()[0] != 103):
            raise ValueError("recovery attempt or job membership changed")
        row = db.execute("SELECT spec,state,attempts,output_hash FROM jobs WHERE key=?", (key,)).fetchone()
        attempt = db.execute("SELECT job_key,started,ended,outcome FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
        if (row is None or json.loads(row[0]) != spec or row[1:3] != ("verified", 1)
                or not standing.current_output(old, key, row[3]) or attempt is None
                or attempt[0] != key or attempt[2] is None or attempt[3] != "verified"):
            raise ValueError("recovery verified qualification custody changed")
        manifest = read(old / "admissions" / (spec["scientific_key"] + ".json"))
        if not (datetime.fromisoformat(manifest["locked_at"]).timestamp()
                <= datetime.fromisoformat(selected["selected_utc"]).timestamp() <= attempt[1]):
            raise ValueError("recovery prospective selection changed")
    with copied_database(old / "programme.sqlite3") as db:
        rows = db.execute("SELECT id,trigger,receipt FROM cycles WHERE id>=152").fetchall()
        if (len(rows) != 1 or rows[0][:2] != (152, "commissioning")
                or json.loads(rows[0][2]) != cycle or db.execute("SELECT count(*) FROM cycles").fetchone()[0] != 152):
            raise ValueError("recovery cycle custody changed")
    retained = Path(previous["old_runtime"])
    if (not retained.is_absolute() or retained.resolve() != retained or retained == old
            or retained == Path(cfg["predecessor"])):
        raise ValueError("invalid retained v2 identity")
    with existing_lock(retained / "cycle.lock"), existing_lock(retained / "dispatcher.lock"):
        retained_cfg = runner.verify_snapshot(retained)
        if (retained_cfg["source_revision"] != OLD_REVISION
                or digest(retained / "config.json") != previous["old_config_sha256"]
                or retained_cfg.get("predecessor") != cfg["predecessor"]
                or retained_cfg.get("mode") != "real"
                or retained_cfg.get("successor") != "standing-v1"
                or digest(retained / "predecessor.json") != digest(old / "predecessor.json")):
            raise ValueError("retained v2 source or predecessor changed")
        for name, identity in previous["databases"].items():
            if name not in ("jobs.sqlite3", "programme.sqlite3"):
                raise ValueError("unexpected retained ledger")
            with copied_database(retained / name) as db:
                if (custody.logical_digest(db) != identity["logical_sha256"]
                        or digest(retained / name) != identity["old_file_sha256"]):
                    raise ValueError("retained v2 ledger changed")
                if name == "jobs.sqlite3":
                    if dict(db.execute("SELECT key,value FROM settings")) != previous["old_pause_settings"]:
                        raise ValueError("retained v2 health hold changed")
                    custody.check_jobs(retained, db)
        if set(previous["databases"]) != {"jobs.sqlite3", "programme.sqlite3"}:
            raise ValueError("both retained v2 ledgers required")
        if previous["old_pause_settings"].get("pause_reason") != "postflight_health":
            raise ValueError("original v2 health hold unavailable")
        if custody.tree_manifest(retained) != previous["evidence_sha256"]:
            raise ValueError("retained v2 evidence changed")
        if standing.launch_state(standing.LABEL, [str(retained / "control"), "scheduled-cycle"]) != "absent":
            raise ValueError("retained v2 consumer is not absent")
    source_files = {name: digest(old / name) for name in
                    ("config.json", "predecessor.json", "preparation.json", "commissioning.json", "cycles/152.json")}
    return {"kind": "provider_partial_recovery_v1", "failed_cycle_id": 152,
            "prior_preparation_sha256": source_files["preparation.json"],
            "failed_commissioning_sha256": source_files["commissioning.json"],
            "source_files_sha256": source_files,
            "history_directory": "recovery-predecessor/" + source_files["commissioning.json"],
            "retained_v2": {"root": str(retained), "source_revision": OLD_REVISION,
                            "config_sha256": previous["old_config_sha256"],
                            "pause_settings": previous["old_pause_settings"],
                            "databases": previous["databases"],
                            "evidence_sha256": previous["evidence_sha256"]}}


def inspect(old, new, source, expected, recovery=False):
    if any(p.is_symlink() for p in (old, new, source)):
        raise ValueError("symlink runtime or source")
    old, new, source = old.resolve(), new.resolve(), source.resolve()
    if new.exists() or old == new or old in new.parents or source in new.parents or new in old.parents:
        raise ValueError("target must be a fresh separate runtime")
    revision = source_identity(source, expected)
    cfg = runner.verify_snapshot(old)
    if (cfg["source_revision"] != (RECOVERY_REVISION if recovery else OLD_REVISION)
            or cfg["mode"] != "real" or cfg.get("successor") != "standing-v1"):
        raise ValueError("old runtime is not the reviewed v3 recovery identity" if recovery else "old runtime is not the reviewed v2 identity")
    if revision == cfg["source_revision"]:
        raise ValueError("new source must supersede the old runtime")
    for name in ("cycle.lock", "dispatcher.lock"):
        if (old / name).is_symlink() or not (old / name).is_file():
            raise ValueError("old successor lock files unavailable")
    args = [str(old / "control"), "scheduled-cycle"]
    saved = standing.load_schedule(standing.schedule_path(standing.LABEL), standing.LABEL, args)
    live = standing.launch_state(standing.LABEL, args)
    if live not in ("owned", "absent") or (live == "owned" and saved is None):
        raise ValueError("unknown or foreign scheduler")
    if recovery and (live != "absent" or saved is not None):
        raise ValueError("recovery requires an already stopped schedule")
    evidence = custody.tree_manifest(old)
    model = read(old / "model-status.json")
    if not str(model.get("state", "")).startswith("paused"):
        raise ValueError("model lane must remain paused")
    databases = {}
    for name in ("jobs.sqlite3", "programme.sqlite3"):
        with copied_database(old / name) as db:
            databases[name] = {"logical_sha256": custody.logical_digest(db), "old_file_sha256": digest(old / name)}
            if name == "jobs.sqlite3":
                jobs = custody.check_jobs(old, db)
                settings = dict(db.execute("SELECT key,value FROM settings"))
                if settings.get("pause_reason") != ("commissioning_failed" if recovery else "postflight_health"):
                    raise ValueError("recovery cannot dispose of a health or operator hold" if recovery else "exact postflight health hold must be retained")
            elif db.execute("SELECT 1 FROM cycles WHERE finished IS NULL").fetchone():
                raise ValueError("unreconciled programme cycle")
    with existing_lock(Path(cfg["predecessor"]) / "dispatcher.lock"):
        original = original_custody(old, cfg)
    result = {"schema": 1, "status": "plan_only", "old_runtime": str(old),
            "old_revision": cfg["source_revision"], "old_config_sha256": digest(old / "config.json"),
            "old_pause_settings": settings, "new_runtime": str(new), "new_revision": revision,
            "predecessor_root": original["root"], "predecessor_config_sha256": original["config_sha256"],
            "predecessor_pause_settings": original["pause_settings"], "original_custody": original,
            "jobs": jobs, "databases": databases, "evidence_sha256": evidence,
            "schedule_state": live, "saved_schedule": saved, "new_attempts": 0, "model_calls": 0}
    if recovery:
        result["recovery"] = recovery_custody(old, cfg)
    return result


def prepare(old, new, source, expected, mutate=False, recovery=False):
    # Inspect without opening/creating any production lock or ledger for writing.
    plan = inspect(old, new, source, expected, recovery)
    if not mutate:
        with existing_lock(old / "cycle.lock"), existing_lock(old / "dispatcher.lock"):
            return inspect(old, new, source, expected, recovery)
    old, new, source = old.resolve(), new.resolve(), source.resolve()
    with standing.lifecycle_lock(), existing_lock(old / "cycle.lock"), existing_lock(old / "dispatcher.lock"):
        plan = inspect(old, new, source, expected, recovery)
        args = [str(old / "control"), "scheduled-cycle"]
        path = standing.schedule_path(standing.LABEL)
        # Quiesce directly: uninstall_owned would overwrite the health pause.
        if plan["schedule_state"] == "owned":
            subprocess.run(["launchctl", "bootout", f"gui/{__import__('os').getuid()}/{standing.LABEL}"],
                           check=True, capture_output=True, timeout=15)
        if standing.launch_state(standing.LABEL, args) != "absent":
            raise ValueError("old schedule did not stop; retained plist and pause")
        if standing.load_schedule(path, standing.LABEL, args) != plan["saved_schedule"]:
            raise ValueError("schedule changed during quiescence")
        if plan["saved_schedule"] is not None:
            path.unlink()
        # Take custody after stdout flushing at quiescence, without resetting scans.
        quiet = inspect(old, new, source, expected, recovery)
        for name in ("databases", "old_config_sha256", "old_pause_settings", "original_custody", "recovery"):
            if quiet.get(name) != plan.get(name):
                raise ValueError("custody changed while stopping owned schedule")
        original = Path(quiet["predecessor_root"])
        # initialize owns the original predecessor lock itself; do not double-lock.
        runner.initialize(new, source, "real", original)
        # Before inherited released=1 can enter this runtime, install a durable
        # admission hold. Partial preparation never enables generic resume.
        atomic(new / "preparation.json", {"schema": 1, "status": "preparation_incomplete",
                                           "old_runtime": str(old), "new_runtime": str(new),
                                           "commissioning_authorized": False})
        with existing_lock(original / "dispatcher.lock"):
            cfg = runner.verify_snapshot(new)
            if cfg["source_revision"] != expected or cfg["predecessor"] != str(original) or digest(new / "predecessor.json") != quiet["original_custody"]["history_sha256"]:
                raise ValueError("new runtime identity or original custody mismatch")
            with closing(custody.readonly(new / "jobs.sqlite3")) as db:
                if db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] or db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]:
                    raise ValueError("new runtime not empty before clone")
            custody.copy_evidence(old, new, quiet["evidence_sha256"])
            if recovery:
                retained_history = quiet["recovery"]
                for name, expected_hash in retained_history["source_files_sha256"].items():
                    target = new / retained_history["history_directory"] / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as out:
                        out.write((old / name).read_bytes())
                    if digest(target) != expected_hash:
                        raise ValueError("recovery history copy changed")
                if (new / "commissioning.json").exists():
                    raise ValueError("failed commissioning must not become the active marker")
            for name, identity in quiet["databases"].items():
                identity["new_clone_file_sha256"] = custody.clone_database(old / name, new / name, identity["logical_sha256"])
            with copied_database(new / "jobs.sqlite3") as db:
                if dict(db.execute("SELECT key,value FROM settings")) != quiet["old_pause_settings"] or custody.check_jobs(new, db) != quiet["jobs"]:
                    raise ValueError("new pause or job custody mismatch")
            for name, identity in quiet["databases"].items():
                with copied_database(old / name) as db:
                    if custody.logical_digest(db) != identity["logical_sha256"] or digest(old / name) != identity["old_file_sha256"]:
                        raise ValueError("old database changed during preparation")
            if digest(old / "config.json") != quiet["old_config_sha256"] or original_custody(old, read(old / "config.json")) != quiet["original_custody"]:
                raise ValueError("old config or predecessor changed during preparation")
            if custody.tree_manifest(old) != quiet["evidence_sha256"] or custody.tree_manifest(new) != quiet["evidence_sha256"]:
                raise ValueError("evidence changed during preparation")
            if recovery and recovery_custody(old, read(old / "config.json")) != quiet["recovery"]:
                raise ValueError("recovery predecessor changed during preparation")
            if any(standing.launch_state(standing.LABEL, a) != "absent" for a in (args, [str(new / "control"), "scheduled-cycle"])):
                raise ValueError("a consumer appeared during preparation")
            receipt = dict(quiet, status="prepared_paused", new_config_sha256=digest(new / "config.json"),
                           both_schedules_absent=True, recorded_utc=datetime.now(timezone.utc).isoformat(),
                           commissioning_authorized=False)
            receipt.pop("saved_schedule")
            atomic(new / "preparation.json", receipt)
            return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("old-root", "new-root", "source-phase2"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--prepare", action="store_true", help="quiesce owned v2 and create a paused copy; never release")
    parser.add_argument("--recover-provider-partial", action="store_true", help="preserve the exact stopped v3 provider-partial history into a fresh successor")
    args = parser.parse_args()
    result = prepare(args.old_root, args.new_root, args.source_phase2, args.expected_revision,
                     args.prepare, args.recover_provider_partial)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
