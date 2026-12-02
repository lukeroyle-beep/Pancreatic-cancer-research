"""One-use, outcome-bounded commissioning; never install or activate a schedule.

The durable marker is an additional admission hold after an interrupted attempt.
Only this process's private context can pass that hold during the locked cycle.
"""
from contextlib import closing
from contextvars import ContextVar
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import signal
import sqlite3
import subprocess
import os

from .common import atomic, digest, key_for, read
from .commissioning_coverage import coverage_acceptable

_ACTIVE = ContextVar("pdac_commissioning_runtime", default=None)
RECEIPT = "commissioning.json"
DECISION = "approve_one_diagnostic_commissioning"
RECOVERY_REVISION = "571c8975be95801bdab2b27b7d1e8f82a7ce2bea"


def recovery_custody(root, prep):
    """Verify the explicit v3 recovery chain without rewriting its failed marker."""
    from . import runner, standing
    recovery = prep.get("recovery")
    if recovery is None:
        return "postflight_health"
    if (type(recovery) is not dict or recovery.get("kind") != "provider_partial_recovery_v1"
            or prep.get("old_revision") != RECOVERY_REVISION
            or recovery.get("failed_cycle_id") != 152):
        raise ValueError("unknown recovery identity")
    old = Path(prep["old_runtime"])
    failed_hash = recovery["failed_commissioning_sha256"]
    history = recovery["history_directory"]
    if history != "recovery-predecessor/" + failed_hash:
        raise ValueError("invalid recovery history path")
    expected_names = {"config.json", "predecessor.json", "preparation.json",
                      "commissioning.json", "cycles/152.json"}
    files = recovery["source_files_sha256"]
    if set(files) != expected_names:
        raise ValueError("incomplete recovery history")
    for relative, expected in files.items():
        for path in (old / relative, root / history / relative):
            if path.is_symlink() or path.resolve() != path or digest(path) != expected:
                raise ValueError("retained recovery evidence changed")
    if (files["preparation.json"] != recovery["prior_preparation_sha256"]
            or files["commissioning.json"] != failed_hash):
        raise ValueError("recovery digest binding changed")
    failed = read(old / RECEIPT)
    cycle = read(old / "cycles/152.json")
    if (failed.get("status") != "failed_paused" or "failure_class" in failed
            or failed.get("source_revision") != RECOVERY_REVISION
            or failed.get("cycle") != cycle or not coverage_acceptable(cycle)
            or cycle.get("status") != "partial"
            or not failed.get("stop_attempts")
            or failed["stop_attempts"][-1].get("quiescent") is not True
            or failed["stop_attempts"][-1].get("schedule_absent") is not True):
        raise ValueError("old failed cycle is not a stopped provider-partial recovery")
    retained = recovery["retained_v2"]
    v2 = Path(retained["root"])
    prior = read(old / "preparation.json")
    if (str(v2) != prior["old_runtime"] or not v2.is_absolute() or v2.resolve() != v2
            or retained["source_revision"] != prior["old_revision"]
            or retained["config_sha256"] != prior["old_config_sha256"]
            or retained["pause_settings"] != prior["old_pause_settings"]
            or retained["pause_settings"].get("pause_reason") != "postflight_health"
            or digest(v2 / "config.json") != retained["config_sha256"]
            or settings(v2) != retained["pause_settings"]
            or runner.verify_snapshot(v2)["source_revision"] != retained["source_revision"]):
        raise ValueError("retained v2 health hold or identity changed")
    if set(retained["databases"]) != {"jobs.sqlite3", "programme.sqlite3"}:
        raise ValueError("both retained v2 ledgers required")
    for name, entry in retained["databases"].items():
        with closing(readonly(v2, name)) as db:
            if (db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                    or logical_digest(db) != entry["logical_sha256"]
                    or digest(v2 / name) != entry["old_file_sha256"]):
                raise ValueError("retained v2 ledger changed")
    for relative, expected in retained["evidence_sha256"].items():
        path = v2 / relative
        if (Path(relative).is_absolute() or ".." in Path(relative).parts
                or path.is_symlink() or path.resolve() != path or digest(path) != expected):
            raise ValueError("retained v2 evidence changed")
    if standing.launch_state(standing.LABEL, standing.schedule_arguments(v2)) != "absent":
        raise ValueError("retained v2 schedule must remain absent")
    return "commissioning_failed"


def blocked_reason(root):
    root = Path(root).resolve()
    if (root / "review-preparation.json").exists() or (root / "review-preparation.json").is_symlink():
        from . import review_upgrade
        return review_upgrade.blocked_reason(root)
    path = root / RECEIPT
    if _ACTIVE.get() == str(root):
        return None
    prep = root / "preparation.json"
    if not path.exists() and not path.is_symlink():
        # The inherited released=1 flag cannot dispose of the migrated hold.
        if prep.exists() or prep.is_symlink():
            return "commissioning_not_started"
        return None
    try:
        if path.is_symlink() or read(path).get("status") != "accepted_paused":
            return "commissioning_not_accepted"
        receipt = read(path)
        if (prep.is_symlink() or not prep.is_file() or receipt.get("schema_version") != 1
                or receipt.get("preparation_sha256") != digest(prep)
                or receipt.get("disposition_sha256") != key_for(receipt.get("disposition"))
                or receipt.get("source_revision") != read(root / "config.json").get("source_revision")):
            return "commissioning_receipt_invalid"
    except (OSError, ValueError, AttributeError):
        return "commissioning_receipt_invalid"
    return None


def readonly(root, name="jobs.sqlite3"):
    path = Path(root) / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular commissioning ledger required")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)


def settings(root):
    with closing(readonly(root)) as db:
        return dict(db.execute("SELECT key,value FROM settings"))


def logical_digest(db):
    value = sha256()
    for line in db.iterdump():
        value.update(line.encode() + b"\n")
    return value.hexdigest()


def metadata_claim_only(root, db):
    """Extra constraint on the existing claim, not a new executable action."""
    if _ACTIVE.get() != str(Path(root).resolve()):
        return
    receipt = read(Path(root) / RECEIPT)
    if db.execute("SELECT count(*) FROM attempts").fetchone()[0] != receipt["attempts_before"]:
        raise ValueError("commissioning permits one worker attempt only")
    row = db.execute("SELECT spec,attempts,key FROM jobs WHERE state='queued' AND attempts<max_attempts ORDER BY priority,key LIMIT 1").fetchone()
    if row is None:
        raise ValueError("commissioning requires an eligible metadata assignment")
    spec = json.loads(row[0])
    if (row[1] != 0 or key_for(spec) != row[2] or spec.get("action") != "source_qualification_v1"
            or not spec.get("protocol", "").startswith("source-qualification-v1:")):
        raise ValueError("commissioning permits an unattempted metadata assignment only")
    selection = {"key": row[2], "spec": spec, "spec_sha256": key_for(spec),
                 "selected_utc": datetime.now(timezone.utc).isoformat()}
    if "selected_job" in receipt:
        raise ValueError("commissioning selection already consumed")
    receipt["selected_job"] = selection
    atomic(Path(root) / RECEIPT, receipt)
    return row[2]


def schedules_absent(root, old, predecessor):
    from . import runner, standing
    for label, args in (
        (standing.LABEL, standing.schedule_arguments(root)),
        (runner.LABEL, [str(predecessor / "control"), "dispatch"]),
    ):
        path = standing.schedule_path(label)
        if (path.exists() or path.is_symlink()
                or standing.launch_state(label, args) != "absent"):
            raise ValueError("commissioning requires all owned schedules absent")
    # The shared standing label also rules out old v2 registration. Check its
    # exact command explicitly so an ambiguous ownership result cannot pass.
    if standing.launch_state(standing.LABEL, standing.schedule_arguments(old)) != "absent":
        raise ValueError("old standing schedule is not confirmed absent")


def validate(root, disposition):
    from . import runner, standing
    cfg = runner.verify_snapshot(root, require_execution=True)
    if cfg.get("mode") != "real" or not cfg.get("successor"):
        raise ValueError("fixture cannot authorize production commissioning")
    prep_path = root / "preparation.json"
    if prep_path.is_symlink() or not prep_path.is_file():
        raise ValueError("reviewed v2 preparation receipt required")
    prep = read(prep_path)
    if (prep.get("status") != "prepared_paused" or prep.get("new_runtime") != str(root)
            or prep.get("new_revision") != cfg["source_revision"]
            or prep.get("new_config_sha256") != digest(root / "config.json")
            or prep.get("new_attempts") != 0 or prep.get("model_calls") != 0
            or prep.get("both_schedules_absent") is not True):
        raise ValueError("prepared successor identity mismatch")
    expected = {
        "schema_version": 1, "decision": DECISION, "authorized_by": "Luke",
        "preparation_sha256": digest(prep_path),
        "old_runtime": prep["old_runtime"], "old_revision": prep["old_revision"],
        "old_config_sha256": prep["old_config_sha256"],
        "old_pause_settings_sha256": key_for(prep["old_pause_settings"]),
        "new_runtime": str(root), "new_revision": cfg["source_revision"],
        "new_config_sha256": digest(root / "config.json"),
    }
    if (type(disposition) is not dict or set(disposition) != set(expected) | {"attestation"}
            or any(disposition[k] != v for k, v in expected.items())
            or type(disposition["attestation"]) is not str or len(disposition["attestation"].strip()) < 20):
        raise ValueError("exact explicit owner disposition required")
    old = Path(prep["old_runtime"])
    if not old.is_absolute() or old.resolve() != old or old == root:
        raise ValueError("invalid old runtime identity")
    old_cfg = runner.verify_snapshot(old)
    if old_cfg["source_revision"] != prep["old_revision"] or digest(old / "config.json") != prep["old_config_sha256"]:
        raise ValueError("old runtime identity changed")
    previous = settings(old)
    expected_hold = recovery_custody(root, prep)
    if (previous != prep["old_pause_settings"] or settings(root) != previous
            or previous.get("paused") != "1" or previous.get("pause_reason") != expected_hold
            or previous.get("released") != "1"):
        raise ValueError("exact carried-forward health hold required")
    predecessor = standing.check_predecessor(root)
    if (str(predecessor) != prep["predecessor_root"]
            or digest(predecessor / "config.json") != prep["predecessor_config_sha256"]
            or settings(predecessor) != prep["predecessor_pause_settings"]
            or settings(predecessor).get("paused") != "1"):
        raise ValueError("original predecessor pause custody changed")
    for name, entry in prep["databases"].items():
        if name not in ("jobs.sqlite3", "programme.sqlite3"):
            raise ValueError("unexpected prepared ledger")
        for runtime in (old, root):
            with closing(readonly(runtime, name)) as db:
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)] or logical_digest(db) != entry["logical_sha256"]:
                    raise ValueError("prepared ledger custody changed")
    if set(prep["databases"]) != {"jobs.sqlite3", "programme.sqlite3"}:
        raise ValueError("both prepared ledgers required")
    for relative, expected_hash in prep["evidence_sha256"].items():
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("unsafe prepared evidence path")
        for runtime in (old, root):
            path = runtime / relative
            if path.is_symlink() or path.resolve().parent != path.parent or digest(path) != expected_hash:
                raise ValueError("prepared evidence custody changed")
    with closing(readonly(root)) as db:
        if (db.execute("SELECT 1 FROM attempts WHERE ended IS NULL").fetchone()
                or db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone()):
            raise ValueError("unreconciled worker attempt")
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    model = read(root / "model-status.json")
    if model.get("model_calls") != 0 or not str(model.get("state", "")).startswith("paused"):
        raise ValueError("model lane must remain paused with zero calls")
    schedules_absent(root, old, predecessor)
    return prep, cfg, attempts


def accepted(root, cfg, attempts_before, cycle):
    from . import standing
    # A successful worker return cannot dispose of a pause recorded afterwards.
    state = settings(root)
    if state.get("paused") != "0" or state.get("pause_reason") != "":
        return False
    worker = cycle.get("worker", {})
    selection = read(root / RECEIPT).get("selected_job", {})
    if worker.get("key") != selection.get("key") or not selection:
        return False
    if (not coverage_acceptable(cycle) or cycle.get("source_revision") != cfg["source_revision"]
            or worker.get("status") != "verified" or worker.get("post_health") is not True
            or not any(x.get("sha256") for x in cycle.get("discovery", {}).get("searches", []))):
        return False
    with closing(readonly(root)) as db:
        if db.execute("SELECT count(*) FROM attempts").fetchone()[0] != attempts_before + 1:
            return False
        row = db.execute("SELECT spec,state,output_hash FROM jobs WHERE key=?", (worker.get("key"),)).fetchone()
        attempt = db.execute("SELECT job_key,ended,outcome FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
        if attempt is None or attempt[0] != worker.get("key") or attempt[1] is None or attempt[2] != "verified":
            return False
    if (row is None or key_for(json.loads(row[0])) != selection.get("spec_sha256")
            or json.loads(row[0]).get("action") != "source_qualification_v1" or row[1] != "verified"):
        return False
    return standing.current_output(root, worker["key"], row[2])


def commission(root, disposition):
    from . import runner, standing
    root = Path(root).resolve()
    # Read all supplied identity/hold fields before any persistent mutation.
    if (root / RECEIPT).exists() or (root / RECEIPT).is_symlink():
        raise ValueError("commissioning disposition already consumed; no automatic retry")
    prep, cfg, attempts = validate(root, disposition)
    old = Path(prep["old_runtime"])
    with standing.lifecycle_lock(), runner.exclusive(root / "cycle.lock") as cycle_fd:
        if cycle_fd is None:
            raise ValueError("active successor cycle")
        with runner.exclusive(old / "cycle.lock") as old_cycle, runner.exclusive(old / "dispatcher.lock") as old_worker:
            if old_cycle is None or old_worker is None:
                raise ValueError("active old standing consumer")
            if (root / RECEIPT).exists() or (root / RECEIPT).is_symlink():
                raise ValueError("commissioning disposition already consumed")
            prep, cfg, attempts = validate(root, disposition)
            receipt = {"schema_version": 1, "status": "claimed", "started_utc": datetime.now(timezone.utc).isoformat(),
                       "disposition": disposition, "disposition_sha256": key_for(disposition),
                       "source_revision": cfg["source_revision"], "preparation_sha256": digest(root / "preparation.json"),
                       "original_hold": prep["old_pause_settings"], "attempts_before": attempts,
                       "model_calls": 0, "additional_spend_gbp": 0}
            atomic(root / RECEIPT, receipt)
            token = _ACTIVE.set(str(root))
            old_handler = signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(InterruptedError()))
            try:
                # Cycle exclusion remains held until the pause is restored. The
                # worker inherits this fd through the unchanged dispatch path.
                runner.resume(root)
                cycle = standing._cycle_locked(root, cycle_fd, trigger="commissioning", force_discovery=True)
                receipt.update(read(root / RECEIPT))
                receipt["cycle"] = cycle
                schedules_absent(root, old, Path(prep["predecessor_root"]))
                if settings(old) != prep["old_pause_settings"] or settings(Path(prep["predecessor_root"])) != prep["predecessor_pause_settings"]:
                    raise ValueError("retained pause changed during commissioning")
                recovery_custody(root, prep)
                receipt["status"] = "accepted_paused" if accepted(root, cfg, attempts, cycle) else "failed_paused"
            except BaseException as error:
                receipt.update(read(root / RECEIPT))
                receipt.update(status="failed_paused", failure_class=type(error).__name__)
                raise
            finally:
                try:
                    # A failure's more specific health/cleanup reason survives;
                    # the marker retains the originating hold in every case.
                    state = settings(root)
                    if state.get("paused") != "1":
                        runner.pause(root, "commissioning_verified_pending_activation" if receipt["status"] == "accepted_paused" else "commissioning_failed")
                    receipt["finished_utc"] = datetime.now(timezone.utc).isoformat()
                    atomic(root / RECEIPT, receipt)
                finally:
                    signal.signal(signal.SIGTERM, old_handler)
                    _ACTIVE.reset(token)
            return receipt


def stop(root):
    """Stop only this prepared consumer; never resume or change either ancestor."""
    from . import runner, standing
    root = Path(root).resolve()
    cfg = runner.verify_snapshot(root, require_execution=True)
    if cfg.get("mode") != "real" or not cfg.get("successor"):
        raise ValueError("prepared real successor required")
    for name in ("preparation.json", RECEIPT):
        if (root / name).is_symlink() or not (root / name).is_file():
            raise ValueError("exact commissioning identity required")
    prep, receipt = read(root / "preparation.json"), read(root / RECEIPT)
    if (prep.get("status") != "prepared_paused" or prep.get("new_runtime") != str(root)
            or prep.get("new_revision") != cfg["source_revision"]
            or prep.get("new_config_sha256") != digest(root / "config.json")
            or receipt.get("source_revision") != cfg["source_revision"]
            or receipt.get("preparation_sha256") != digest(root / "preparation.json")
            or receipt.get("disposition_sha256") != key_for(receipt.get("disposition"))):
        raise ValueError("exact commissioning identity required")
    old, predecessor = Path(prep["old_runtime"]), Path(prep["predecessor_root"])
    args = standing.schedule_arguments(root)
    with standing.lifecycle_lock():
        if read(root / RECEIPT) != receipt:
            raise ValueError("commissioning receipt changed during lifecycle acquisition")
        event = {"started_utc": datetime.now(timezone.utc).isoformat(),
                 "quiescent": False, "stage": "pause"}
        receipt.setdefault("stop_attempts", []).append(event)
        receipt["status"] = "failed_paused"
        # Hold first. A busy cycle must observe it and finish its own accounting;
        # neither a bootout return code nor a free leader PID proves cleanup.
        atomic(root / RECEIPT, receipt)
        if settings(root).get("paused") != "1":
            runner.pause(root, "commissioning_activation_failed")
        try:
            event["stage"] = "ancestor_custody"
            if (standing.check_predecessor(root) != predecessor
                    or digest(old / "config.json") != prep["old_config_sha256"]
                    or settings(old) != prep["old_pause_settings"]
                    or settings(predecessor) != prep["predecessor_pause_settings"]):
                raise ValueError("retained ancestor custody changed")
            recovery_custody(root, prep)
            event["stage"] = "ownership"
            path = standing.schedule_path(standing.LABEL)
            saved = standing.load_schedule(path, standing.LABEL, args)
            live = standing.launch_state(standing.LABEL, args)
            if live in ("unknown", "foreign") or (live == "owned" and saved is None):
                raise ValueError("schedule ownership unverified; held without unregistering")
            event["stage"] = "unregister"
            if live == "owned":
                subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{standing.LABEL}"],
                               check=True, capture_output=True, timeout=15)
            if standing.launch_state(standing.LABEL, args) != "absent":
                raise ValueError("schedule absence unverified; owned plist retained")
            if standing.load_schedule(path, standing.LABEL, args) != saved:
                raise ValueError("owned schedule changed while stopping")
            if saved is not None:
                path.unlink()
            event["stage"] = "active_workflow"
            for name in ("cycle.lock", "dispatcher.lock"):
                if (root / name).is_symlink() or not (root / name).is_file():
                    raise ValueError("workflow exclusion unavailable")
            with runner.exclusive(root / "cycle.lock") as cycle_fd, runner.exclusive(root / "dispatcher.lock") as worker_fd:
                if cycle_fd is None or worker_fd is None:
                    raise ValueError("active workflow still stopping; wait for retained cleanup")
                with closing(readonly(root)) as db:
                    if (db.execute("SELECT 1 FROM attempts WHERE ended IS NULL").fetchone()
                            or db.execute("SELECT 1 FROM jobs WHERE state='running'").fetchone()):
                        raise ValueError("attempt reconciliation remains outstanding")
                if settings(old) != prep["old_pause_settings"] or settings(predecessor) != prep["predecessor_pause_settings"]:
                    raise ValueError("ancestor pause changed while stopping")
                event.update(stage="complete", quiescent=True, schedule_absent=True)
        except BaseException as error:
            event["failure_class"] = type(error).__name__
            raise
        finally:
            event["finished_utc"] = datetime.now(timezone.utc).isoformat()
            atomic(root / RECEIPT, receipt)
        return {"status": "commissioning_stopped_paused", "quiescent": True, "schedule_absent": True}
