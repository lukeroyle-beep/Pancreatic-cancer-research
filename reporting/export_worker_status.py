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
MODEL_STATES = {"paused_unprotected_subscription_reserve", "disabled", "paused", "active"}
V8_REVISION = "409bb8454a6496fe51adece1c8cf50fd1a985fbd"
V8_CONFIG = "9ea03d655d8870c60a19eaadc9ed637c066e2cc7a70a516a741785217f067210"
REVIEW_STATES = {"pending", "blocked_capabilities", "attempt_reserved", "rejected", "interrupted", "accepted_metadata_plan", "reviewed_no_action", "applying", "applied", "superseded", "invalidated"}
REVIEW_DISPOSITIONS = {"hold", "continue_metadata", "reserved_decision", "complete_existing_scope"}
# Exact reason literals emitted by frozen v8 pdac/health.py:probe.
HEALTH_REASONS = {"storage_below_30GB", "PDAC_disk_budget_250MB", "PDAC_RSS_1GB", "memory_pressure", "household_service", "other_research_active", "health_measurement_unavailable"}
REVIEW_CONTROL_STATES = {"pilot_running", "pilot_passed", "active", "held"}
CYCLE_STATES = {"completed", "partial", "operationally_deferred", "operational_fault", "interrupted"}
REVIEW_STEP_STATES = REVIEW_STATES | {"not_installed", "busy", "paused", "unchanged", "not_due", "no_pending_review", "review_lane_held", "operationally_deferred", "pilot_identity_changed", "attempt_budget_exhausted", "reconciliation_pending", "review_fault"}
REVIEW_ADMISSION_STATES = {"applied", "no_plan", "review_lane_held", "paused", "queue_sufficient", "superseded", "busy", "not_installed", "reconciliation_pending", "invalidated", "review_fault"}
WORKER_RESULT_STATES = STATES | {"idle", "paused", "deferred", "other_research_busy", "busy"}
REVIEW_FAILURE_TYPES = {
    "ReviewTransportIncident": "transport_incident", "ReviewTransportHold": "transport_held",
    "ReviewTransportBlocked": "transport_blocked", "ReviewTransportError": "transport_error",
    "ValueError": "validation_failed", "TimeoutError": "timeout", "OSError": "io_error",
    "TypeError": "invalid_type", "UnicodeError": "encoding_error", "UnicodeDecodeError": "encoding_error",
    "FileNotFoundError": "io_error", "PermissionError": "io_error", "JSONDecodeError": "validation_failed",
}
PUBLIC_SOURCE = re.compile(r"^(?:MED:[1-9][0-9]{0,8}|PMC:PMC[1-9][0-9]{0,8}|GSE[1-9][0-9]{0,9}|FIGSHARE:[1-9][0-9]{0,11}\.v[1-9][0-9]{0,4})$")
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
    if raw["runtime"] == "pdac-standing-v8" and (raw["source_revision"] != V8_REVISION or raw.get("config_sha256") != V8_CONFIG):
        raise ValueError("unreviewed v8 configuration or revision")
    observed = utc(raw["observed_utc"])
    jobs = {}
    for owner, source in ((raw["runtime"], raw["live"]), ("pdac-original-pilot", raw["predecessor"])):
        if owner not in {"pdac-standing-v2", "pdac-standing-v3", "pdac-standing-v8", "pdac-original-pilot"}:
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
    if raw["runtime"] == "pdac-standing-v8":
        add_v8_report(report, raw)
    return report


def current_files(paths):
    files = [p for base in paths for p in (base, Path(str(base) + "-wal")) if p.exists()]
    return {str(p): digest(p) for p in files}


def capture(runtime, reporting_manifest=None):
    runtime = runtime.resolve()
    if runtime.name not in {"pdac-standing-v2", "pdac-standing-v3", "pdac-standing-v8"}:
        raise ValueError("only explicitly reviewed runtimes are supported")
    if runtime.name == "pdac-standing-v8":
        return capture_v8(runtime, reporting_manifest=reporting_manifest)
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


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def key_for(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def read_json(path, tracked, *, limit=2000000):
    """Bounded reporting input, held stable until the capture finishes."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("unsafe reporting receipt")
    data = path.read_bytes()
    checksum = hashlib.sha256(data).hexdigest()
    prior = tracked.setdefault(path, checksum)
    if prior != checksum:
        raise ValueError("receipt changed during capture")
    return json.loads(data)


def require(condition, message="reporting lineage mismatch"):
    if not condition:
        raise ValueError(message)


def checked_hash(value):
    require(type(value) is str and SHA.fullmatch(value))
    return value


def public_source(value):
    require(type(value) is str and PUBLIC_SOURCE.fullmatch(value))
    return value


def clean_cycle(row, runtime=None, tracked=None):
    if not row:
        return None
    receipt = json.loads(row["receipt"]) if row.get("receipt") else {}
    if runtime is not None and row.get("finished") is not None:
        stored = read_json(runtime / "cycles" / (str(integer(row["id"])) + ".json"), tracked)
        require(stored == receipt, "cycle receipt does not match copied ledger")
    statuses = CYCLE_STATES
    review_stages = REVIEW_STEP_STATES
    admission_states = REVIEW_ADMISSION_STATES
    worker_states = WORKER_RESULT_STATES
    return {
        "id": integer(row["id"]), "started_at": utc(row["started"]), "finished_at": utc(row.get("finished")),
        "trigger": row["trigger"] if row["trigger"] in {"launchd", "manual", "commissioning"} else "unclassified",
        "state": receipt.get("status") if receipt.get("status") in statuses else "unfinished" if row.get("finished") is None else "unclassified",
        "worker_state": receipt.get("worker", {}).get("status") if receipt.get("worker", {}).get("status") in worker_states else "unclassified",
        "review_admission": receipt.get("review_admission", {}).get("status") if receipt.get("review_admission", {}).get("status") in admission_states else "unclassified",
        "review_staging": receipt.get("research_review", {}).get("status") if receipt.get("research_review", {}).get("status") in review_stages else "unclassified",
        "review_reasoning": receipt.get("review_reasoning", {}).get("status") if receipt.get("review_reasoning", {}).get("status") in review_stages else "unclassified",
        "model_dispatches": integer(receipt.get("model_calls", 0)),
        "postflight_healthy": receipt.get("worker", {}).get("post_health") if type(receipt.get("worker", {}).get("post_health")) is bool else None,
        "receipt_sha256": digest(runtime / "cycles" / (str(row["id"]) + ".json")) if runtime is not None and row.get("finished") is not None else None,
    }


def verify_review(runtime, row, attempt, job_rows, cycles, tracked):
    """Independent stdlib custody reconciliation; no worker imports or model calls.

    Reads public metadata receipts and accepted structured proposals. Never reads
    response-private.json, measurement files, scientific outcomes, or account data.
    The result verifies identities/allowed transitions, not prose entailment.
    """
    identifier = checked_hash(row["id"])
    require(row["status"] in REVIEW_STATES)
    report = {"id": identifier, "created_at": utc(row["created"]), "state": row["status"],
              "origin": row.get("origin") if row.get("origin") in {"production_model", "fixture"} else None,
              "attempt": None, "dispositions": [], "ranked_candidates": [], "lineage": None}
    if attempt:
        require(attempt["kind"] == "production")
        require(attempt["outcome"] in {"reserved", "accepted", "interrupted"} | set(REVIEW_FAILURE_TYPES))
        purpose = attempt.get("purpose") or "initial_commissioning"
        require(purpose in {"initial_commissioning", "commissioning_recovery", "routine"})
        report["attempt"] = {"reserved_at": utc(attempt["started"]), "dispatched_at": utc(attempt.get("dispatch_started")),
                             "completed_at": utc(attempt.get("completed")), "outcome": "rejected" if attempt["outcome"] in REVIEW_FAILURE_TYPES else attempt["outcome"], "purpose": purpose, "failure_category": REVIEW_FAILURE_TYPES.get(attempt["outcome"])}
    if not row.get("response"):
        require(not attempt or attempt["outcome"] != "accepted")
        return report
    require(attempt and attempt["outcome"] == "accepted" and attempt.get("completed") is not None)
    require(row["origin"] == "production_model")
    packet = json.loads(row["packet"])
    proposal = json.loads(row["response"])
    require(packet["packet_id"] == identifier == key_for(packet["content"]))
    require(packet["content"]["runtime_revision"] == V8_REVISION)
    require(packet["runtime_binding"]["config_sha256"] == V8_CONFIG)
    require(packet["runtime_binding"]["root"] == str(runtime))
    require(packet["runtime_binding"]["protocol_source_sha256"] == digest(runtime / "snapshot/protocols.json"))
    require(proposal["packet_id"] == identifier)
    folder = runtime / "reviews" / identifier
    require(read_json(folder / "evidence.json", tracked) == packet)
    retained = read_json(folder / "proposal.json", tracked)
    require(retained["proposal"] == proposal and retained["origin"] == "production_model" and retained["scientific_approval"] is False)
    evidence_items = [item for name in ("evidence", "negative_events", "coverage", "failures", "integrity_exclusions") for item in packet["content"].get(name, [])]
    evidence = {item["id"]: item for item in evidence_items}
    require(len(evidence) == len(evidence_items))
    assessments = proposal["assessments"]
    require(len(assessments) == 5 and {x["stream"] for x in assessments} == STREAMS)
    for assessment in assessments:
        require(assessment["disposition"] in REVIEW_DISPOSITIONS)
        require(all(eid in evidence and evidence[eid]["stream"] == assessment["stream"] for eid in assessment["evidence_ids"]))
        report["dispositions"].append({"strand": assessment["stream"], "disposition": assessment["disposition"]})
    candidates = {item["id"]: item for item in packet["content"]["candidates"]}
    require(len(candidates) == len(packet["content"]["candidates"]))
    for rank, action in enumerate(proposal["next_actions"], 1):
        candidate = candidates[checked_hash(action["candidate_id"])]
        require(candidate["stream"] in STREAMS)
        require(action["evidence_ids"] == [candidate["evidence_id"]])
        require(candidate["evidence_id"] in evidence and evidence[candidate["evidence_id"]]["stream"] == candidate["stream"])
        report["ranked_candidates"].append({"rank": rank, "candidate_id": action["candidate_id"],
             "strand": candidate["stream"], "source_id": public_source(candidate["source_id"]),
             "state": "admitted" if rank == 1 and row["status"] == "applied" else "proposed"})
    if row["status"] != "applied":
        return report
    require(proposal["next_actions"])
    candidate = candidates[proposal["next_actions"][0]["candidate_id"]]
    receipt = json.loads(row["receipt"])
    job_id = checked_hash(row["job_key"])
    require(receipt["key"] == job_id)
    job = job_rows[job_id]
    spec = json.loads(job["spec"])
    require(job["key"] == key_for(spec))
    require(spec["action"] == "source_qualification_v1" and spec["stream"] == candidate["stream"])
    scientific_id = checked_hash(receipt["scientific_key"])
    require(spec["scientific_key"] == scientific_id)
    manifest_path = runtime / "admissions" / (scientific_id + ".json")
    manifest = read_json(manifest_path, tracked)
    require(spec["manifest_sha256"] == key_for(manifest))
    require(manifest["scientific_key"] == scientific_id and manifest["stream"] == candidate["stream"])
    require(manifest["action"] == "source_qualification_v1" and manifest["assignment_type"] == "source_qualification")
    source, = manifest["inputs"]
    require(source["format"] == "europepmc_core", "reviewed lineage metadata format changed")
    require(source["source_id"] == candidate["source_id"] and source["sha256"] == candidate["blob_sha"] == spec["input_sha256"])
    require(source["size_bytes"] == candidate["bytes"] and 1 <= source["size_bytes"] <= 250000)
    blob = runtime / "inputs" / (checked_hash(source["sha256"]) + ".blob")
    # This path is admitted public indexed metadata, never a measurement matrix.
    require(blob.stat().st_size == source["size_bytes"] and digest(blob) == source["sha256"])
    tracked[blob] = source["sha256"]
    expected_spec = {"stream": manifest["stream"], "protocol": manifest["protocol_version"] + ":" + manifest["protocol_sha256"],
                     "priority": manifest["priority_inputs"]["priority"], "action": manifest["action"], "scientific_key": scientific_id,
                     "manifest_sha256": key_for(manifest), "input_sha256": source["sha256"]}
    require(spec == expected_spec)
    identity = {"mode": manifest["mode"], "assignment_type": manifest["assignment_type"], "stream": manifest["stream"],
                "question_id": manifest["question_id"], "protocol_version": manifest["protocol_version"], "protocol_sha256": manifest["protocol_sha256"],
                "inputs": [{"role": source["role"], "format": source["format"], "source_id": source["source_id"], "evidence_identity_sha256": source["metadata_sha256"]}]}
    require(key_for(identity) == scientific_id)
    result_path = runtime / "results" / (job_id + ".json")
    result = read_json(result_path, tracked)
    require(job["state"] == "verified" and digest(result_path) == job["output_hash"])
    require(result["verified"] is True and result["classification"] == "public_source_metadata_qualification")
    require(result["source_payload_sha256"] == source["sha256"] and result["source_metadata"]["source_id"] == source["source_id"])
    require(key_for(result["source_metadata"]) == source["metadata_sha256"])
    require(result["verification"]["basis"] == "same pinned metadata response" and result["verification"]["external_outcome_access"] == "none")
    require(result["verification"]["independent_reader"] == "SQLite JSON")
    require(result["evidence_decision"]["human_scientific_review_required"] is True)
    matching = []
    for cycle in cycles:
        value = json.loads(cycle["receipt"]) if cycle.get("receipt") else {}
        admission = value.get("review_admission", {})
        if admission.get("packet_id") == identifier and admission.get("status") == "applied":
            require(admission["selected_admission"]["key"] == job_id)
            require(admission["selected_admission"]["scientific_key"] == scientific_id)
            require(value["worker"]["key"] == job_id and value["worker"]["status"] == "verified")
            matching.append(clean_cycle(cycle, runtime, tracked))
    require(len(matching) == 1, "applied review must bind one retained execution cycle")
    report["lineage"] = {
        "verified": True, "packet_content_sha256": identifier,
        "evidence_file_sha256": digest(folder / "evidence.json"),
        "accepted_response_sha256": hashlib.sha256(row["response"].encode()).hexdigest(),
        "proposal_file_sha256": digest(folder / "proposal.json"),
        "job_id": job_id, "scientific_id": scientific_id,
        "manifest_file_sha256": digest(manifest_path), "manifest_canonical_sha256": key_for(manifest),
        "input_sha256": source["sha256"], "result_sha256": job["output_hash"],
        "job_attempts": integer(job["attempts"]), "job_state": job["state"],
        "applied_cycle": matching[0],
        "evidence_path": "research/phase2/evidence/review-recovery-20261202/v8-natural-cycle.json",
        "independent_audit_path": "research/phase2/evidence/review-recovery-20261202/v8-independent-runtime-audit.json",
        "verification_scope": "Identity and allowed-action custody independently reconciled by this read-only exporter. Two metadata readers used the same pinned source bytes; no independent biological evidence or prose-entailment proof.",
    }
    return report


def capture_v8(runtime, reporting_manifest=None):
    """Only the exact reviewed v8 layout is admitted, including configuration pin."""
    require(runtime.name == "pdac-standing-v8")
    tracked = {}
    config = read_json(runtime / "config.json", tracked)
    require(config["source_revision"] == V8_REVISION and tracked[runtime / "config.json"] == V8_CONFIG, "unreviewed v8 revision/configuration")
    require(config.get("launch_protocol") == "python-entry-v1")
    require(len(config["snapshot_sha256"]) == 56)
    checks = {p: digest(runtime / "snapshot" / p) == sha for p, sha in config["snapshot_sha256"].items()}
    require(all(checks.values()))
    tracked.update({runtime / "snapshot" / p: sha for p, sha in config["snapshot_sha256"].items()})
    history = read_json(runtime / "predecessor.json", tracked)
    require(tracked[runtime / "predecessor.json"] == config["predecessor_sha256"])
    preparation = read_json(runtime / "review-preparation.json", tracked)
    release = read_json(runtime / "review-upgrade-release.json", tracked)
    require(preparation["new_config_sha256"] == V8_CONFIG and preparation["scientific_protocol_changed"] is False)
    require(release["preparation_sha256"] == tracked[runtime / "review-preparation.json"] and release["config_sha256"] == V8_CONFIG)
    original = [j for j in history["jobs"] if j["stream"] == "PCR-005" and j["action"] == "rna"]
    require(len(original) == 1 and original[0]["state"] == "verified" and original[0]["attempts"] == 1)
    require(original[0]["output_hash"] == "54688aa8f4543acb5e395aa03502d58b6640cd38af1d69ab83cb3b2f9727a57e")
    paths = [runtime / "jobs.sqlite3", runtime / "programme.sqlite3"]
    before = current_files(paths)
    with tempfile.TemporaryDirectory(prefix="pdac-v8-reporting-") as scratch:
        dbs = {}
        try:
            for path in paths:
                copied = Path(scratch) / path.name
                shutil.copyfile(path, copied)
                wal = Path(str(path) + "-wal")
                if wal.exists():
                    shutil.copyfile(wal, Path(str(copied) + "-wal"))
                db = sqlite3.connect(copied.as_uri() + "?mode=ro", uri=True)
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                dbs[path.name] = db
            require(current_files(paths) == before, "ledger changed during copy")
            jobs_db, programme = dbs["jobs.sqlite3"], dbs["programme.sqlite3"]
            job_rows = {row["key"]: dict(row) for row in jobs_db.execute("SELECT key,stream,state,attempts,spec,output_hash,reason,updated FROM jobs")}
            settings = dict(jobs_db.execute("SELECT key,value FROM settings"))
            attempt_times = {row["job_key"]: dict(row) for row in jobs_db.execute("SELECT job_key,min(started) started,max(ended) ended FROM attempts GROUP BY job_key")}
            rows = []
            for job in job_rows.values():
                row = dict(job); spec = json.loads(row.pop("spec"))
                require(spec["action"] == "source_qualification_v1", "unreviewed v8 executable type")
                row["action"] = spec["action"]
                times = attempt_times.get(row["key"], {})
                row.update(started_at=times.get("started"), finished_at=times.get("ended"), updated_at=row.pop("updated"))
                output = runtime / "results" / (row["key"] + ".json")
                row["output_checksum_matches"] = bool(row["output_hash"]) and output.is_file() and digest(output) == row["output_hash"]
                if row["state"] == "verified":
                    require(row["output_checksum_matches"])
                    tracked[output] = row["output_hash"]
                rows.append(row)
            cycles = [dict(x) for x in programme.execute("SELECT id,started,finished,trigger,receipt FROM cycles ORDER BY id DESC")]
            control_rows = [dict(x) for x in programme.execute("SELECT state,config_sha256,pilot_id,reason,updated FROM research_review_control")]
            require(len(control_rows) == 1 and control_rows[0]["config_sha256"] == V8_CONFIG)
            control = control_rows[0]
            require(control["state"] in REVIEW_CONTROL_STATES)
            attempts = {row["review_id"]: dict(row) for row in programme.execute("SELECT review_id,started,outcome,kind,dispatch_started,completed,purpose FROM research_review_attempts WHERE kind='production'")}
            commissioned = {row[0] for row in programme.execute("SELECT json_extract(receipt, '$.pilot_id') FROM research_review_control_history") if type(row[0]) is str and SHA.fullmatch(row[0])}
            for attempt in attempts.values():
                if attempt.get("purpose") is None:
                    attempt["purpose"] = "initial_commissioning" if attempt["review_id"] in commissioned else "routine"
            review_rows = [dict(x) for x in programme.execute("SELECT id,packet,created,status,response,origin,job_key,receipt FROM research_reviews ORDER BY created DESC")]
            reviews = [verify_review(runtime, row, attempts.get(row["id"]), job_rows, cycles, tracked) for row in review_rows]
            model = read_json(runtime / "model-status.json", tracked)
            health = read_json(runtime / "health/latest-cycle.json", tracked)
            require(type(health["healthy"]) is bool)
            require(all(x in HEALTH_REASONS for x in health["reasons"]), "new health reason requires reporting review")
            raw = {"observed_utc": datetime.now(timezone.utc).isoformat(), "runtime": runtime.name,
                   "source_revision": V8_REVISION, "config_sha256": V8_CONFIG, "snapshot_checks": checks,
                   "live": {"settings": settings, "jobs": rows}, "predecessor": {"settings": {}, "jobs": []},
                   "programme_settings": dict(programme.execute("SELECT key,value FROM settings")),
                   "cycles": {"last": cycles[0] if cycles else {}}, "model-status.json": {"value": model},
                   "health_gate": {"observed_at": utc(health["observed_utc"]), "healthy": health["healthy"], "reasons": health["reasons"], "receipt_sha256": tracked[runtime / "health/latest-cycle.json"]},
                   "review_lane": {"state": control["state"], "updated_at": utc(control["updated"]), "pilot_id": checked_hash(control["pilot_id"]),
                       "counts": {"reservations": len(attempts), "dispatch_attempts": sum(x["dispatch_started"] is not None for x in attempts.values()), "completed": sum(x["completed"] is not None for x in attempts.values()), "accepted": sum(x["outcome"] == "accepted" for x in attempts.values())},
                       "reviews": reviews, "last_cycle": clean_cycle(cycles[0], runtime, tracked) if cycles else None},
                   "inherited_custody": {"history_sha256": tracked[runtime / "predecessor.json"], "preparation_sha256": tracked[runtime / "review-preparation.json"],
                        "original_archive_id": checked_hash(original[0]["key"]), "original_archive_result_sha256": checked_hash(original[0]["output_hash"]), "original_archive_attempts": 1,
                        "original_pause_recorded": preparation["original_custody"]["pause_settings"].get("paused") == "1", "historical_holds_retained": len(preparation["retained_holds"])}}
            raw["review_lane"]["purpose_counts"] = {}
            for purpose in ("initial_commissioning", "commissioning_recovery", "routine"):
                selected = [x for x in reviews if x["attempt"] and x["attempt"]["purpose"] == purpose]
                raw["review_lane"]["purpose_counts"][purpose] = {"reservations": len(selected), "dispatch_attempts": sum(x["attempt"]["dispatched_at"] is not None for x in selected), "completed": sum(x["attempt"]["completed_at"] is not None for x in selected), "accepted": sum(x["attempt"]["outcome"] == "accepted" for x in selected)}
        finally:
            for db in dbs.values():
                db.close()
    try:
        proc = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/uk.lukeroyle.pdac.standing.v1"], capture_output=True, text=True, timeout=5)
        match = re.search(r"\n\s*arguments = \{\n(.*?)\n\s*\}", proc.stdout, re.S)
        actual = [line.strip() for line in match[1].splitlines()] if match else []
        expected = [config["python"], "-B", str(runtime / "snapshot/control.py"), "--root", str(runtime), "scheduled-cycle"]
        exact = actual == expected
        schedule = {"returncode": proc.returncode, "service_not_found": "Could not find service" in proc.stderr, "expected_control": exact, "expected_action": exact}
        for name, pattern in (("runs", r"\bruns = (\d+)"), ("last_exit_code", r"last exit code = (\d+)"), ("interval_seconds", r"run interval = (\d+)"), ("active_count", r"\bactive count = (\d+)")):
            match = re.search(pattern, proc.stdout)
            schedule[name] = int(match[1]) if match else None
        if reporting_manifest is not None:
            require(proc.returncode == 0, "reporting wrapper registration unavailable")
            wrapper = verify_reporting_wrapper(runtime, config, actual, reporting_manifest, schedule.get("interval_seconds"))
            schedule.update(expected_control=True, expected_action=True, reporting_wrapper_verified=True)
            raw["reporting_wrapper"] = wrapper
        raw["schedule"] = schedule
    except (OSError, subprocess.TimeoutExpired):
        if reporting_manifest is not None:
            raise ValueError("reporting wrapper registration unavailable")
        raw["schedule"] = {"returncode": None}
    require(current_files(paths) == before and all(digest(p) == checksum for p, checksum in tracked.items()), "source changed during observation")
    raw["database_hashes_stable"] = True
    return raw


def add_v8_report(report, raw):
    """Project independently checked v8 objects; no arbitrary worker prose."""
    # These objects are constructed only by capture_v8. Receipt imports must pass
    # the full public-schema validator below before being admitted to the Site.
    report["review_lane"] = raw["review_lane"]
    report["health_gate"] = raw["health_gate"]
    report["inherited_custody"] = raw["inherited_custody"]
    report["inherited_custody"]["scope"] = "Retained v8 predecessor custody. The original worker and result file were not freshly inspected by this observation."
    report["counts"]["verified_synthetic_reproductions"] = 1
    report["counts_scope"] = "Metadata counts describe current v8 logical jobs; the one synthetic reproduction is historical verified predecessor custody, not a new execution."
    report["preserved_holds"]["original_worker_paused"] = None
    report["preserved_holds"]["original_worker_reason"] = "not_reobserved"
    report["preserved_holds"]["historical_original_worker_paused"] = raw["inherited_custody"]["original_pause_recorded"]
    report["preserved_holds"]["worker_model_calls"] = raw["review_lane"]["counts"]["dispatch_attempts"]
    report["next_target"] = {
        "task": "Qualify the next eligible public metadata job; stage another research review only when new evidence and cadence permit",
        "state": "queued_behind_pause" if report["worker"]["state"] == "paused" else "eligible_when_health_gate_passes" if not raw["health_gate"]["healthy"] else "eligible_at_next_natural_cycle",
        "start_condition": "Existing worker health and shared-resource checks must pass. Reviews remain limited to one routine reservation per 24 hours and three per seven days; a timer wake-up is not a promised execution time. Scientific gates remain unchanged.",
        "evidence_path": "research/phase2/review-policy-v2.md",
    }
    report["health_gate"]["explanation"] = "The last retained preflight failed a household-service health check, so useful work was deferred. This observation ran no new health probe." if not raw["health_gate"]["healthy"] and "household_service" in raw["health_gate"]["reasons"] else "Retained health observation only; the exporter does not run a fresh health probe."
    report["review_lane"]["scope"] = "Automated metadata-informed planning and allowlisted metadata admission; no scientific gate or publication approval."
    report["review_lane"]["policy_path"] = "research/phase2/review-policy-v2.md"
    report["review_lane"]["model"] = "gpt-5.6-luna"
    report["review_lane"]["routine_minimum_interval_seconds"] = 86400
    report["review_lane"]["routine_maximum_per_seven_days"] = 3
    if raw.get("reporting_wrapper"):
        require(raw["reporting_wrapper"]["report_source_revision"] == report["source_revision"])
        report["refresh_mode"] = "scheduled_readonly_export"
        report["observation_interval_seconds"] = 900
        report["refresh_explanation"] = "After the existing 15-minute worker invocation ends, a separate read-only reporter verifies permitted evidence and uploads changes with authenticated readback. Unchanged, invalid or failed exports retain the last good observation."
        report["worker"]["timer_observation"] = "registered_verified_reporting_wrapper"
        report["reporting"] = {"manifest_sha256": raw["reporting_wrapper"]["manifest_sha256"], "trigger": "after_existing_worker", "interval_seconds": 900}
    report["limitations"] = [
        "Snapshot observation is separate from Site refresh time; current Mac activity is unknown between observations.",
        "An active timer/review setting is not evidence of a model turn or scientific result at every wake-up.",
        "The natural review-to-job path is operationally verified; metadata agreement uses the same pinned bytes and is not independent biological validation.",
        "Current v8 was inspected read-only. Historical original-worker custody is retained separately; no health, operator, scientific or review gate was changed.",
    ]


def verify_reporting_wrapper(runtime, config, actual_arguments, manifest_path, interval_seconds):
    """Recognize a separately reviewed wrapper, never adopt arbitrary argv."""
    from launch_reporting import read_manifest, original_identity, reporter_identity, wrapped_arguments
    manifest_path = Path(manifest_path).resolve()
    require(len(actual_arguments) == 8 and actual_arguments[3:7] == ["launch", "--manifest", str(manifest_path), "--manifest-sha256"], "unexpected reporting launcher")
    checksum = checked_hash(actual_arguments[7])
    manifest = read_manifest(manifest_path, checksum)
    require(manifest["runtime_root"] == str(runtime) and manifest["source_revision"] == V8_REVISION and manifest["config_sha256"] == V8_CONFIG)
    require(manifest["original_program_arguments"] == [config["python"], "-B", str(runtime / "snapshot/control.py"), "--root", str(runtime), "scheduled-cycle"])
    require(actual_arguments == wrapped_arguments(manifest, manifest_path, checksum) and interval_seconds == 900)
    original_identity(manifest)
    reporter_identity(manifest)
    return {"manifest_sha256": checksum, "report_source_revision": manifest["report_source_revision"]}


def _object(properties, optional=()):
    return {"type": "object", "properties": properties,
            "required": [key for key in properties if key not in optional], "additionalProperties": False}


def _enum(*values):
    return {"enum": list(values)}


_N = {"type": "integer", "minimum": 0}
_B = {"type": "boolean"}
_H = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
_R = {"type": "string", "pattern": "^[a-f0-9]{40}$"}
_T = {"type": "string", "format": "date-time", "maxLength": 40}
_NN = {"anyOf": [_N, {"type": "null"}]}
_TN = {"anyOf": [_T, {"type": "null"}]}
_HN = {"anyOf": [_H, {"type": "null"}]}
_BN = {"anyOf": [_B, {"type": "null"}]}
_SOURCE = {"type": "string", "pattern": PUBLIC_SOURCE.pattern}
_COUNT_SCHEMA = _object({k: _N for k in ("reservations", "dispatch_attempts", "completed", "accepted")})
_CYCLE_SCHEMA = _object({
    "id": _N, "started_at": _T, "finished_at": _TN,
    "trigger": _enum("launchd", "manual", "commissioning", "unclassified"),
    "state": _enum(*sorted(CYCLE_STATES), "unfinished", "unclassified"),
    "worker_state": _enum(*sorted(WORKER_RESULT_STATES), "unclassified"),
    "review_admission": _enum(*sorted(REVIEW_ADMISSION_STATES), "unclassified"),
    "review_staging": _enum(*sorted(REVIEW_STEP_STATES), "unclassified"),
    "review_reasoning": _enum(*sorted(REVIEW_STEP_STATES), "unclassified"),
    "model_dispatches": _N, "postflight_healthy": _BN, "receipt_sha256": _HN,
})
_LINEAGE_SCHEMA = _object({
    "verified": {"const": True}, "packet_content_sha256": _H, "evidence_file_sha256": _H,
    "accepted_response_sha256": _H, "proposal_file_sha256": _H,
    "job_id": _H, "scientific_id": _H, "manifest_file_sha256": _H,
    "manifest_canonical_sha256": _H, "input_sha256": _H, "result_sha256": _H,
    "job_attempts": _N, "job_state": {"const": "verified"}, "applied_cycle": _CYCLE_SCHEMA,
    "evidence_path": {"const": "research/phase2/evidence/review-recovery-20261202/v8-natural-cycle.json"},
    "independent_audit_path": {"const": "research/phase2/evidence/review-recovery-20261202/v8-independent-runtime-audit.json"},
    "verification_scope": {"const": "Identity and allowed-action custody independently reconciled by this read-only exporter. Two metadata readers used the same pinned source bytes; no independent biological evidence or prose-entailment proof."},
})
_REVIEW_SCHEMA = _object({
    "id": _H, "created_at": _T, "state": _enum(*sorted(REVIEW_STATES)), "origin": _enum("production_model", None),
    "attempt": {"anyOf": [{"type": "null"}, _object({"reserved_at": _T, "dispatched_at": _TN, "completed_at": _TN,
         "outcome": _enum("reserved", "accepted", "rejected", "interrupted", "failed", "blocked"),
         "purpose": _enum("initial_commissioning", "commissioning_recovery", "routine"),
         "failure_category": _enum(*sorted(set(REVIEW_FAILURE_TYPES.values())), None)})]},
    "dispositions": {"type": "array", "maxItems": 5, "items": _object({"strand": _enum(*sorted(STREAMS)), "disposition": _enum(*sorted(REVIEW_DISPOSITIONS))})},
    "ranked_candidates": {"type": "array", "maxItems": 3, "items": _object({"rank": {"type": "integer", "minimum": 1, "maximum": 3}, "candidate_id": _H, "strand": _enum(*sorted(STREAMS)), "source_id": _SOURCE, "state": _enum("admitted", "proposed")})},
    "lineage": {"anyOf": [{"type": "null"}, _LINEAGE_SCHEMA]},
})
_JOB_SCHEMA = _object({
    "id": _H, "worker": _enum("pdac-standing-v2", "pdac-standing-v3", "pdac-standing-v8", "pdac-original-pilot"),
    "strand": _enum(*sorted(STREAMS)), "kind": _enum("metadata", "synthetic_reproduction", "readiness"),
    "task": _enum(*ACTIONS.values()), "state": _enum(*sorted(STATES)), "attempts": _N,
    "started_at": _TN, "finished_at": _TN, "updated_at": _TN, "result_verified": _B, "result_sha256": _HN,
    "result": _enum("Metadata and declared access checked; no biological result.", "Archived synthetic calculation reproduced; not biological validation.", None),
    "blocker": _enum(*REASONS.values(), "An unclassified condition needs operator review.", None),
})
_REPORT_PROPERTIES = {
    "schema_version": {"const": 1}, "observed_at": _T,
    "observed_london": {"type": "string", "pattern": "^[0-9]{2} [A-Z][a-z]{2} [0-9]{4}, [0-9]{2}:[0-9]{2}:[0-9]{2} (GMT|BST)$"},
    "source_revision": _R, "source_kind": {"const": "sanitized_local_readonly_snapshot"},
    "capture_method": {"const": "Stable DB/WAL byte copies, read-only SQLite transactions on disposable copies, installed-source and verified-result checksums; read-only timer inspection."},
    "capture_verified": {"const": True}, "observation_interval_seconds": _enum(None, 900),
    "refresh_mode": _enum("dated_snapshot", "scheduled_readonly_export"),
    "refresh_explanation": _enum("This is a dated snapshot, not a live connection to the Mac. Re-export and import a newer permitted snapshot to refresh the report. A 15-minute worker timer does not refresh the hosted Site.", "After the existing 15-minute worker invocation ends, a separate read-only reporter verifies permitted evidence and uploads changes with authenticated readback. Unchanged, invalid or failed exports retain the last good observation."),
    "worker": _object({
        "id": _enum("pdac-standing-v2", "pdac-standing-v3", "pdac-standing-v8"), "installed_revision": _R,
        "state": _enum("paused", "observed_unpaused"), "pause_code": _enum(*REASONS, "unclassified", None),
        "blocker": _enum(*REASONS.values(), "Review the retained operator condition.", None),
        "active_invocations": _NN, "timer_interval_seconds": _NN, "timer_launches": _NN,
        "timer_last_exit_code": _NN, "timer_verified": _B,
        "timer_observation": _enum("registered_exact_runtime", "registered_verified_reporting_wrapper", "queried_service_not_found", "unavailable"),
        "timer_observation_scope": {"const": "Exact standing-worker service in the reporting process user’s GUI domain; no global scheduler inference."},
        "last_cycle": _NN, "last_cycle_started_at": _TN, "last_cycle_finished_at": _TN,
        "last_cycle_trigger": _enum("launchd", "manual", "commissioning", None), "next_discovery_due_at": _TN,
    }),
    "counts": _object({"verified_metadata_jobs": _N, "verified_synthetic_reproductions": _N, "queued_jobs": _N, "running_jobs": _N,
                       "metadata_by_strand": _object({k: _N for k in sorted(STREAMS)}, optional=STREAMS)}),
    "jobs": {"type": "array", "maxItems": 10000, "items": _JOB_SCHEMA},
    "preserved_holds": _object({
        "original_worker_paused": _BN, "original_worker_reason": _enum("operator_pause", "unclassified", "not_reobserved"),
        "model_state": _enum(*sorted(MODEL_STATES), "held", "unknown"), "worker_model_calls": _NN,
        "previous_standing_worker_paused": _B, "previous_standing_worker_reason": _enum(*REASONS, "unclassified"),
        "historical_original_worker_paused": _B,
    }, optional=("previous_standing_worker_paused", "previous_standing_worker_reason", "historical_original_worker_paused")),
    "next_target": _object({
        "task": _enum("Qualify one eligible public-study metadata record through the existing queue", "Qualify the next eligible public metadata job; stage another research review only when new evidence and cadence permit"),
        "state": _enum("queued_behind_pause", "eligibility_requires_fresh_checks", "queued_behind_failed_commissioning", "eligible_when_health_gate_passes", "eligible_at_next_natural_cycle"),
        "start_condition": _enum("Luke’s explicit staged diagnostic release, a clean reviewed installation, preserved custody, healthy preflight/postflight, one verified pilot and accepted natural timer operation. Existing priority/key ordering chooses the job; no promised start time.", "Keep the failed commissioning held. Review the retained partial discovery and release evidence with Luke; the consumed one-use disposition cannot authorize another commissioning attempt. No automatic retry or promised execution time.", "Existing worker health and shared-resource checks must pass. Reviews remain limited to one routine reservation per 24 hours and three per seven days; a timer wake-up is not a promised execution time. Scientific gates remain unchanged."),
        "evidence_path": _enum("research/phase2/worker-release-decision-2026-12-02.md", "research/phase2/review-policy-v2.md"),
    }),
    "limitations": {"type": "array", "maxItems": 8, "items": _enum(
        "Snapshot observation is separate from Site refresh time; current Mac activity is unknown between observations.",
        "Timer success and merged source repairs do not establish an installed-worker release.",
        "Job completion is not independent scientific validation. Repeated attempts never add another logical result.",
        "No hosted read-only Mac feed has been configured; no health, operator or model pause was changed.",
        "An active timer/review setting is not evidence of a model turn or scientific result at every wake-up.",
        "The natural review-to-job path is operationally verified; metadata agreement uses the same pinned bytes and is not independent biological validation.",
        "Current v8 was inspected read-only. Historical original-worker custody is retained separately; no health, operator, scientific or review gate was changed.")},
    "commissioning": _object({
        "status": _enum("failed_paused", "accepted_paused", "running", "interrupted_paused"), "started_at": _TN, "finished_at": _TN, "selected_job_id": _HN,
        "cycle_status": _enum("partial", "verified", "operationally_deferred", "completed", "unclassified"),
        "selected_output_verified": _B, "postflight_healthy": _B, "quiescent_stop_recorded": _B,
        "result": _enum("A selected metadata output passed, but the complete commissioning did not pass; production activation is not established.", "Read the recorded commissioning disposition; this alone does not prove natural scheduled operation."),
    }),
    "health_gate": _object({"observed_at": _T, "healthy": _B, "reasons": {"type": "array", "maxItems": 8, "items": _enum(*sorted(HEALTH_REASONS))}, "receipt_sha256": _H,
        "explanation": _enum("The last retained preflight failed a household-service health check, so useful work was deferred. This observation ran no new health probe.", "Retained health observation only; the exporter does not run a fresh health probe.")}),
    "review_lane": _object({
        "state": _enum(*sorted(REVIEW_CONTROL_STATES)), "updated_at": _T, "pilot_id": _H,
        "counts": _COUNT_SCHEMA, "purpose_counts": _object({k: _COUNT_SCHEMA for k in ("initial_commissioning", "commissioning_recovery", "routine")}),
        "reviews": {"type": "array", "maxItems": 1000, "items": _REVIEW_SCHEMA}, "last_cycle": {"anyOf": [_CYCLE_SCHEMA, {"type": "null"}]},
        "scope": {"const": "Automated metadata-informed planning and allowlisted metadata admission; no scientific gate or publication approval."},
        "policy_path": {"const": "research/phase2/review-policy-v2.md"}, "model": {"const": "gpt-5.6-luna"},
        "routine_minimum_interval_seconds": {"const": 86400}, "routine_maximum_per_seven_days": {"const": 3},
    }),
    "inherited_custody": _object({"history_sha256": _H, "preparation_sha256": _H, "original_archive_id": _H,
        "original_archive_result_sha256": _H, "original_archive_attempts": {"const": 1}, "original_pause_recorded": _B, "historical_holds_retained": _N,
        "scope": {"const": "Retained v8 predecessor custody. The original worker and result file were not freshly inspected by this observation."}}),
    "reporting": _object({"manifest_sha256": _H, "trigger": {"const": "after_existing_worker"}, "interval_seconds": {"const": 900}}),
    "counts_scope": {"const": "Metadata counts describe current v8 logical jobs; the one synthetic reproduction is historical verified predecessor custody, not a new execution."},
}
REPORT_SCHEMA = _object(_REPORT_PROPERTIES, optional=("commissioning", "health_gate", "review_lane", "inherited_custody", "counts_scope", "reporting"))
REPORT_SCHEMA["$schema"] = "https://json-schema.org/draft/2020-12/schema"


def _validate_schema(value, schema):
    if "anyOf" in schema:
        for option in schema["anyOf"]:
            try:
                _validate_schema(value, option)
                return
            except ValueError:
                pass
        raise ValueError("no allowed schema variant")
    if "const" in schema:
        require(type(value) is type(schema["const"]) and value == schema["const"], "fixed reporting value changed")
    if "enum" in schema:
        require(any(type(value) is type(item) and value == item for item in schema["enum"]), "unapproved reporting value")
    kind = schema.get("type")
    if kind == "object":
        require(type(value) is dict, "reporting object required")
        require(set(schema["required"]) <= set(value) <= set(schema["properties"]), "unexpected reporting field")
        for name, item in value.items():
            _validate_schema(item, schema["properties"][name])
    elif kind == "array":
        require(type(value) is list and len(value) <= schema.get("maxItems", 10000), "reporting array bound")
        for item in value:
            _validate_schema(item, schema["items"])
    elif kind == "integer":
        require(type(value) is int and value >= schema.get("minimum", 0) and value <= schema.get("maximum", 2**53 - 1), "invalid reporting count")
    elif kind == "boolean":
        require(type(value) is bool)
    elif kind == "null":
        require(value is None)
    elif kind == "string":
        require(type(value) is str and len(value) <= schema.get("maxLength", 2000), "reporting text bound")
        if "pattern" in schema:
            require(re.fullmatch(schema["pattern"], value) is not None, "reporting identifier mismatch")
        if schema.get("format") == "date-time":
            utc(value)


def validate_report(report):
    """Strict shared public schema + cross-field identities; returns a fresh copy.

    Exact duplicate job rows collapse; contradictory duplicates, altered counts,
    arbitrary prose, unknown fields and unverifiable lineage fail closed. This
    validates reporting integrity, not independent truth of a supplied snapshot.
    Only an authorized exporter/caller may attest live observation.
    """
    _validate_schema(report, REPORT_SCHEMA)
    result = json.loads(canonical(report))
    require(result["observed_london"] == uk(result["observed_at"]))
    require(datetime.fromisoformat(utc(result["observed_at"])).timestamp() <= datetime.now(timezone.utc).timestamp() + 300, "future worker observation rejected")
    unique = {}
    for job in result["jobs"]:
        if job["id"] in unique:
            require(unique[job["id"]] == job, "conflicting duplicate reporting job")
        unique[job["id"]] = job
        require(job["result_verified"] == (job["state"] == "verified"))
        require((job["result_sha256"] is not None) == job["result_verified"])
        expected_kind = {ACTIONS["source_qualification_v1"]: "metadata", ACTIONS["rna"]: "synthetic_reproduction", ACTIONS["scientific_gate"]: "readiness"}[job["task"]]
        require(job["kind"] == expected_kind)
    result["jobs"] = sorted(unique.values(), key=lambda x: x["id"])
    metadata = [j for j in unique.values() if j["kind"] == "metadata" and j["result_verified"]]
    counts = result["counts"]
    require(counts["verified_metadata_jobs"] == len(metadata))
    require(counts["metadata_by_strand"] == dict(Counter(j["strand"] for j in metadata)))
    require(counts["queued_jobs"] == sum(j["state"] == "queued" for j in unique.values()))
    require(counts["running_jobs"] == sum(j["state"] == "running" for j in unique.values()))
    scheduled = result["refresh_mode"] == "scheduled_readonly_export"
    require((result["observation_interval_seconds"] == 900) == scheduled)
    require(("reporting" in result) == scheduled)
    require(result["refresh_explanation"] == REPORT_SCHEMA["properties"]["refresh_explanation"]["enum"][1 if scheduled else 0], "refresh explanation contradicts reporting mode")
    if scheduled:
        require(result["worker"]["timer_interval_seconds"] == 900)
        require(result["worker"]["timer_verified"] and result["worker"]["timer_observation"] == "registered_verified_reporting_wrapper")
    if result["worker"]["id"] == "pdac-standing-v8":
        require(result["worker"]["installed_revision"] == V8_REVISION)
        require({"health_gate", "review_lane", "inherited_custody", "counts_scope"} <= set(result))
        require(all(j["worker"] == "pdac-standing-v8" and j["kind"] == "metadata" for j in unique.values()))
        require(counts["verified_synthetic_reproductions"] == 1)
        lane = result["review_lane"]
        require(len({r["id"] for r in lane["reviews"]}) == len(lane["reviews"]))
        expected_counts = {"reservations": 0, "dispatch_attempts": 0, "completed": 0, "accepted": 0}
        purpose_counts = {k: dict(expected_counts) for k in ("initial_commissioning", "commissioning_recovery", "routine")}
        for review in lane["reviews"]:
            attempt = review["attempt"]
            if attempt:
                for target in (expected_counts, purpose_counts[attempt["purpose"]]):
                    target["reservations"] += 1
                    target["dispatch_attempts"] += attempt["dispatched_at"] is not None
                    target["completed"] += attempt["completed_at"] is not None
                    target["accepted"] += attempt["outcome"] == "accepted"
            if review["dispositions"]:
                require(len(review["dispositions"]) == 5 and {d["strand"] for d in review["dispositions"]} == STREAMS)
                require(attempt and attempt["outcome"] == "accepted")
            require([c["rank"] for c in review["ranked_candidates"]] == list(range(1, len(review["ranked_candidates"]) + 1)))
            lineage = review["lineage"]
            if lineage:
                require(review["state"] == "applied" and lineage["packet_content_sha256"] == review["id"])
                require(attempt and attempt["outcome"] == "accepted" and attempt["completed_at"] is not None)
                job = unique.get(lineage["job_id"])
                require(job and job["result_verified"] and job["result_sha256"] == lineage["result_sha256"] and job["attempts"] == lineage["job_attempts"])
                require(review["ranked_candidates"] and review["ranked_candidates"][0]["state"] == "admitted" and review["ranked_candidates"][0]["strand"] == job["strand"])
                require(lineage["applied_cycle"]["review_admission"] == "applied" and lineage["applied_cycle"]["worker_state"] == "verified")
            else:
                require(review["state"] != "applied")
        require(lane["counts"] == expected_counts and lane["purpose_counts"] == purpose_counts)
        require(result["preserved_holds"]["worker_model_calls"] == lane["counts"]["dispatch_attempts"])
        require(result["preserved_holds"]["original_worker_paused"] is None and result["preserved_holds"]["original_worker_reason"] == "not_reobserved")
    else:
        require(not ({"health_gate", "review_lane", "inherited_custody", "counts_scope"} & set(result)))
        require(counts["verified_synthetic_reproductions"] == sum(j["kind"] == "synthetic_reproduction" and j["result_verified"] for j in unique.values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--runtime", type=Path)
    source.add_argument("--receipt", type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--reporting-manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = capture(args.runtime, reporting_manifest=args.reporting_manifest) if args.runtime else json.loads(args.receipt.read_text())
        report = validate_report(sanitize(raw, args.source_revision))
        write_report(report, args.output)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        # Do not echo paths or content from a possibly private source.
        print(json.dumps({"ok": False, "error_type": type(exc).__name__, "last_observation_preserved": True}))
        return 1
    print(json.dumps({"ok": True, "observed_at": report["observed_at"], "counts": report["counts"], "worker_state": report["worker"]["state"], "timer_verified": report["worker"]["timer_verified"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
