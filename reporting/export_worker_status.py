#!/usr/bin/env python3
"""Produce a small, allowlisted report without opening a production SQLite database.

No worker imports, service probes, schedule changes, health releases, or data analysis.
All SQLite work is on disposable DB/WAL copies. An unsuccessful refresh leaves the
previous output byte-for-byte intact. Output contains only reporting fields.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
from zoneinfo import ZoneInfo

SCHEMA = 1
STREAMS = {f"PCR-{i:03d}" for i in range(1, 6)}
ACTIONS = {
    "source_qualification_v1": "Check a public study’s metadata and declared access",
    "rna": "Reproduce the archived synthetic RNA folding benchmark",
    "scientific_gate": "Check whether the scientific inputs are ready",
}
STATES = {"queued", "running", "verified", "blocked", "failed", "interrupted"}
REASONS = {
    "postflight_health": "A health measurement failed after a completed job. The exact failing check was not retained; the durable hold remains.",
    "operator_pause": "The operator has kept this worker paused.",
    "blocked_full_130_gene_score": "The full 130-gene score and matching measured inputs are not established.",
    "blocked_independent_measured_cohort": "A donor-independent cohort with the required measured inputs is missing.",
    "candidate_pair_pending_assay_pairing_rights_and_precision": "Pairing, assay coverage, rights and precision still need verification.",
    "candidate_combination_pending_measurements_and_model": "The original measurements and model are not yet available together.",
    "interrupted": "An interrupted attempt is retained for reconciliation.",
    "process_group_cleanup_failed": "Worker cleanup was not verified; the hold remains.",
    "commissioning_failed": "The bounded commissioning did not pass every release condition; the worker remains paused.",
    "commissioning_failed_paused": "The bounded commissioning did not pass every release condition; the worker remains paused.",
}
MODEL_STATES = {"paused_unprotected_subscription_reserve", "disabled", "paused"}
SHA = re.compile(r"^[a-f0-9]{64}$")
REV = re.compile(r"^[a-f0-9]{40}$")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc(value):
    if value is None:
        return None
    if isinstance(value, (float, int)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp lacks timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def uk(value):
    if value is None:
        return None
    return datetime.fromisoformat(utc(value)).astimezone(ZoneInfo("Europe/London")).strftime("%d %b %Y, %H:%M:%S %Z")


def integer(value, *, nullable=False):
    if value is None and nullable:
        return None
    if type(value) is not int or value < 0:
        raise ValueError("invalid nonnegative count")
    return value


def clean_job(row, worker):
    key = row["key"]
    if not SHA.fullmatch(key) or row["stream"] not in STREAMS:
        raise ValueError("unknown job identity or stream")
    action = row["action"]
    if action not in ACTIONS or row["state"] not in STATES:
        raise ValueError("unknown action or state")
    verified = row["state"] == "verified"
    if verified and (row.get("output_checksum_matches") is not True or not SHA.fullmatch(row.get("output_hash") or "")):
        raise ValueError("verified output identity could not be checked")
    reason = row.get("reason")
    return {
        "id": key, "worker": worker, "strand": row["stream"],
        "kind": "metadata" if action == "source_qualification_v1" else "synthetic_reproduction" if action == "rna" else "readiness",
        "task": ACTIONS[action], "state": row["state"],
        "attempts": integer(row["attempts"]),
        "started_at": utc(row.get("started_at")), "finished_at": utc(row.get("finished_at")),
        "updated_at": utc(row.get("updated_at")),
        "result_verified": verified,
        "result_sha256": row.get("output_hash") if verified else None,
        "result": "Metadata and declared access checked; no biological result." if verified and action == "source_qualification_v1" else "Archived synthetic calculation reproduced; not biological validation." if verified and action == "rna" else None,
        "blocker": REASONS.get(reason, "An unclassified condition needs operator review." if reason else None),
    }


def sanitize(raw, source_revision):
    if not REV.fullmatch(source_revision):
        raise ValueError("source revision must be an exact commit")
    if raw.get("database_hashes_stable") is not True:
        raise ValueError("inconsistent read snapshot")
    if not raw.get("snapshot_checks") or not all(v is True for v in raw["snapshot_checks"].values()):
        raise ValueError("installed source checksum mismatch")
    if not REV.fullmatch(raw["source_revision"]):
        raise ValueError("unknown installed revision")
    observed = utc(raw["observed_utc"])
    jobs = {}
    for owner, source in ((raw["runtime"], raw["live"]), ("pdac-original-pilot", raw["predecessor"])):
        if owner not in {"pdac-standing-v2", "pdac-standing-v3", "pdac-original-pilot"}:
            raise ValueError("unreviewed runtime identity")
        for row in source["jobs"]:
            job = clean_job(row, owner)
            # Logical identity, never number of rows/attempts. Reject contradictory duplicates.
            if job["id"] in jobs and jobs[job["id"]] != job:
                raise ValueError("conflicting duplicate logical job")
            jobs[job["id"]] = job
    rows = sorted(jobs.values(), key=lambda x: x["id"])
    schedule = raw.get("schedule", {})
    schedule_verified = schedule.get("returncode") == 0 and schedule.get("expected_control") is True and schedule.get("expected_action") is True
    settings = raw["live"]["settings"]
    paused = settings.get("paused") == "1"
    if settings.get("paused") not in {"0", "1"}:
        raise ValueError("unknown pause setting")
    pause_reason = settings.get("pause_reason")
    verified_metadata = [j for j in rows if j["kind"] == "metadata" and j["result_verified"]]
    by_strand = dict(sorted(Counter(j["strand"] for j in verified_metadata).items()))
    last = raw.get("cycles", {}).get("last") or {}
    model = raw.get("model-status.json", {}).get("value", {})
    report = {
        "schema_version": SCHEMA,
        "observed_at": observed,
        "observed_london": uk(observed),
        "source_revision": source_revision,
        "source_kind": "sanitized_local_readonly_snapshot",
        "capture_method": "Stable DB/WAL byte copies, read-only SQLite transactions on disposable copies, installed-source and verified-result checksums; read-only timer inspection.",
        "capture_verified": True,
        "observation_interval_seconds": None,
        "refresh_mode": "dated_snapshot",
        "refresh_explanation": "This is a dated snapshot, not a live connection to the Mac. Re-export and import a newer permitted snapshot to refresh the report. A 15-minute worker timer does not refresh the hosted Site.",
        "worker": {
            "id": raw["runtime"], "installed_revision": raw["source_revision"],
            "state": "paused" if paused else "observed_unpaused",
            "pause_code": pause_reason if pause_reason in REASONS else "unclassified" if pause_reason else None,
            "blocker": REASONS.get(pause_reason, "Review the retained operator condition." if pause_reason else None),
            "active_invocations": integer(schedule.get("active_count"), nullable=True) if schedule_verified else None,
            "timer_interval_seconds": integer(schedule.get("interval_seconds"), nullable=True) if schedule_verified else None,
            "timer_launches": integer(schedule.get("runs"), nullable=True) if schedule_verified else None,
            "timer_last_exit_code": schedule.get("last_exit_code") if schedule_verified and type(schedule.get("last_exit_code")) is int else None,
            "timer_verified": schedule_verified,
            "timer_observation": "registered_exact_runtime" if schedule_verified else "queried_service_not_found" if schedule.get("service_not_found") else "unavailable",
            "timer_observation_scope": "Exact standing-worker service in the reporting process user’s GUI domain; no global scheduler inference.",
            "last_cycle": integer(last.get("id"), nullable=True),
            "last_cycle_started_at": utc(last.get("started")),
            "last_cycle_finished_at": utc(last.get("finished")),
            "last_cycle_trigger": last.get("trigger") if last.get("trigger") in {"launchd", "manual", "commissioning"} else None,
            "next_discovery_due_at": utc(float(raw["programme_settings"]["next_discovery"])) if raw.get("programme_settings", {}).get("next_discovery") else None,
        },
        "counts": {
            "verified_metadata_jobs": len(verified_metadata),
            "verified_synthetic_reproductions": sum(j["kind"] == "synthetic_reproduction" and j["result_verified"] for j in rows),
            "queued_jobs": sum(j["state"] == "queued" for j in rows),
            "running_jobs": sum(j["state"] == "running" for j in rows),
            "metadata_by_strand": by_strand,
        },
        "jobs": rows,
        "preserved_holds": {
            "original_worker_paused": raw["predecessor"]["settings"].get("paused") == "1",
            "original_worker_reason": "operator_pause" if raw["predecessor"]["settings"].get("pause_reason") == "operator_pause" else "unclassified",
            "model_state": model.get("state") if model.get("state") in MODEL_STATES else "unknown",
            "worker_model_calls": integer(model.get("model_calls"), nullable=True),
        },
        "next_target": {
            "task": "Qualify one eligible public-study metadata record through the existing queue",
            "state": "queued_behind_pause" if paused else "eligibility_requires_fresh_checks",
            "start_condition": "Luke’s explicit staged diagnostic release, a clean reviewed installation, preserved custody, healthy preflight/postflight, one verified pilot and accepted natural timer operation. Existing priority/key ordering chooses the job; no promised start time.",
            "evidence_path": "research/phase2/worker-release-decision-2026-12-02.md",
        },
        "limitations": [
            "Snapshot observation is separate from Site refresh time; current Mac activity is unknown between observations.",
            "Timer success and merged source repairs do not establish an installed-worker release.",
            "Job completion is not independent scientific validation. Repeated attempts never add another logical result.",
            "No hosted read-only Mac feed has been configured; no health, operator or model pause was changed.",
        ],
    }
    if raw.get("prior_settings"):
        report["preserved_holds"]["previous_standing_worker_paused"] = raw["prior_settings"].get("paused") == "1"
        report["preserved_holds"]["previous_standing_worker_reason"] = raw["prior_settings"].get("pause_reason") if raw["prior_settings"].get("pause_reason") in REASONS else "unclassified"
    commissioning = raw.get("commissioning.json")
    if commissioning:
        status = commissioning.get("status")
        if status not in {"failed_paused", "accepted_paused", "running", "interrupted_paused"}:
            raise ValueError("unknown commissioning state")
        cycle = commissioning.get("cycle") or {}
        selected = commissioning.get("selected_job") or {}
        selected_id = selected.get("key")
        if selected_id and not SHA.fullmatch(selected_id):
            raise ValueError("invalid commissioning job identity")
        report["commissioning"] = {
            "status": status,
            "started_at": utc(commissioning.get("started_utc")),
            "finished_at": utc(commissioning.get("finished_utc")),
            "selected_job_id": selected_id,
            "cycle_status": cycle.get("status") if cycle.get("status") in {"partial", "verified", "operationally_deferred", "completed"} else "unclassified",
            "selected_output_verified": cycle.get("worker", {}).get("status") == "verified",
            "postflight_healthy": cycle.get("worker", {}).get("post_health") is True,
            "quiescent_stop_recorded": any(x.get("quiescent") is True and x.get("schedule_absent") is True for x in commissioning.get("stop_attempts", [])),
            "result": "A selected metadata output passed, but the complete commissioning did not pass; production activation is not established." if status == "failed_paused" else "Read the recorded commissioning disposition; this alone does not prove natural scheduled operation.",
        }
        if status == "failed_paused":
            report["next_target"]["state"] = "queued_behind_failed_commissioning"
            report["next_target"]["start_condition"] = "Keep the failed commissioning held. Review the retained partial discovery and release evidence with Luke; the consumed one-use disposition cannot authorize another commissioning attempt. No automatic retry or promised execution time."
    return report


def current_files(paths):
    files = [p for base in paths for p in (base, Path(str(base) + "-wal")) if p.exists()]
    return {str(p): digest(p) for p in files}


def capture(runtime):
    runtime = runtime.resolve()
    if runtime.name not in {"pdac-standing-v2", "pdac-standing-v3"}:
        raise ValueError("only reviewed v2/v3 runtimes are supported")
    predecessor = runtime.parent / "pdac"
    paths = [runtime / "jobs.sqlite3", runtime / "programme.sqlite3", predecessor / "jobs.sqlite3"]
    prior = runtime.parent / "pdac-standing-v2" if runtime.name == "pdac-standing-v3" else None
    if prior:
        paths.append(prior / "jobs.sqlite3")
    stable_files = [runtime / name for name in ("config.json", "model-status.json", "commissioning.json", "preparation.json") if (runtime / name).is_file()]
    before = current_files(paths)
    config_before = {str(p): digest(p) for p in stable_files}
    with tempfile.TemporaryDirectory(prefix="pdac-reporting-") as scratch:
        copies = {}
        for path in paths:
            dest = Path(scratch) / path.parent.name / path.name
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(path, dest)
            wal = Path(str(path) + "-wal")
            if wal.exists():
                shutil.copyfile(wal, Path(str(dest) + "-wal"))
            copies[path] = dest
        if current_files(paths) != before:
            raise ValueError("ledger changed during copy; keep last observation")
        def connection(path):
            db = sqlite3.connect(copies[path].as_uri() + "?mode=ro", uri=True)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            return db
        def jobs(root):
            with connection(root / "jobs.sqlite3") as db:
                rows = [dict(x) for x in db.execute("SELECT key,stream,state,attempts,spec,output_hash,reason,updated FROM jobs")]
                settings = dict(db.execute("SELECT key,value FROM settings"))
                attempt_times = {row["job_key"]: dict(row) for row in db.execute("SELECT job_key,min(started) started,max(ended) ended FROM attempts GROUP BY job_key")}
            for row in rows:
                spec = json.loads(row.pop("spec"))
                row["action"] = spec["action"]
                times = attempt_times.get(row["key"], {})
                row["started_at"] = times.get("started")
                row["finished_at"] = times.get("ended")
                row["updated_at"] = row.pop("updated")
                output = root / "results" / (row["key"] + ".json")
                row["output_checksum_matches"] = bool(row["output_hash"]) and output.is_file() and digest(output) == row["output_hash"]
            return {"jobs": rows, "settings": settings}
        prior_settings = None
        if prior:
            with connection(prior / "jobs.sqlite3") as db:
                prior_settings = dict(db.execute("SELECT key,value FROM settings"))
        config = json.loads((runtime / "config.json").read_text())
        raw = {"observed_utc": datetime.now(timezone.utc).isoformat(), "runtime": runtime.name, "source_revision": config["source_revision"],
               "live": jobs(runtime), "predecessor": jobs(predecessor), "prior_settings": prior_settings,
               "snapshot_checks": {p: digest(runtime / "snapshot" / p) == sha for p, sha in config["snapshot_sha256"].items()},
               "model-status.json": {"value": json.loads((runtime / "model-status.json").read_text())}}
        with connection(runtime / "programme.sqlite3") as db:
            raw["programme_settings"] = dict(db.execute("SELECT key,value FROM settings"))
            last = db.execute("SELECT id,started,finished,trigger FROM cycles ORDER BY id DESC LIMIT 1").fetchone()
            raw["cycles"] = {"last": dict(last) if last else {}}
        try:
            proc = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/uk.lukeroyle.pdac.standing.v1"], capture_output=True, text=True, timeout=5)
            schedule = {"service_not_found": "Could not find service" in proc.stderr, "returncode": proc.returncode, "expected_control": str(runtime / "control") in proc.stdout, "expected_action": "scheduled-cycle" in proc.stdout}
            for name, pattern in (("runs", r"\bruns = (\d+)"), ("last_exit_code", r"last exit code = (\d+)"), ("interval_seconds", r"run interval = (\d+)"), ("active_count", r"\bactive count = (\d+)")):
                match = re.search(pattern, proc.stdout)
                schedule[name] = int(match[1]) if match else None
            raw["schedule"] = schedule
        except (OSError, subprocess.TimeoutExpired):
            raw["schedule"] = {"returncode": None}
        for name in ("commissioning.json", "preparation.json"):
            if (runtime / name).is_file():
                raw[name] = json.loads((runtime / name).read_text())
        if current_files(paths) != before or {str(p): digest(p) for p in stable_files} != config_before:
            raise ValueError("source changed during observation; keep last observation")
        raw["database_hashes_stable"] = True
        return raw


def write_report(report, output):
    """Fail closed on older observations, atomically replace successful newer data."""
    if output.exists():
        previous = json.loads(output.read_text())
        if datetime.fromisoformat(report["observed_at"]) < datetime.fromisoformat(previous["observed_at"]):
            raise ValueError("older snapshot rejected; last observation preserved")
        if report["observed_at"] == previous["observed_at"] and report != previous:
            raise ValueError("conflicting observation rejected")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".worker-report-", dir=output.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, output)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--runtime", type=Path)
    source.add_argument("--receipt", type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = capture(args.runtime) if args.runtime else json.loads(args.receipt.read_text())
        report = sanitize(raw, args.source_revision)
        write_report(report, args.output)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        # Do not echo paths or content from a possibly private source.
        print(json.dumps({"ok": False, "error_type": type(exc).__name__, "last_observation_preserved": True}))
        return 1
    print(json.dumps({"ok": True, "observed_at": report["observed_at"], "counts": report["counts"], "worker_state": report["worker"]["state"], "timer_verified": report["worker"]["timer_verified"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
