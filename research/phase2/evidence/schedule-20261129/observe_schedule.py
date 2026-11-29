#!/usr/bin/env python3
"""Observe a natural launchd cycle without dispatching or modifying the worker."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def launch_state(label):
    result = subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}/{label}"],
                            capture_output=True, text=True, check=True, timeout=10)
    fields = {}
    for key in ("state", "runs", "last exit code", "run interval", "pid", "active count"):
        match = re.search(r"^\s*" + re.escape(key) + r" = (.+)$", result.stdout, re.M)
        if match:
            fields[key] = match[1]
    return {"observed_utc": utc(), "fields": fields}


def ledger_state(root):
    with sqlite3.connect((root / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True,
                         timeout=2) as db:
        db.row_factory = sqlite3.Row
        jobs = [dict(row) for row in db.execute(
            "SELECT stream,key,state,attempts,max_attempts,reason,output_hash FROM jobs ORDER BY stream")]
        settings = dict(db.execute("SELECT key,value FROM settings"))
        attempt_count = db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    outputs = {}
    for job in jobs:
        if job["output_hash"]:
            path = root / "results" / (job["key"] + ".json")
            outputs[job["stream"]] = {"sha256": digest(path), "mtime_ns": path.stat().st_mtime_ns}
            if outputs[job["stream"]]["sha256"] != job["output_hash"]:
                raise ValueError("Retained output digest differs from ledger")
    return {"jobs": jobs, "settings": settings, "attempt_count": attempt_count,
            "eligible_queued_jobs": sum(j["state"] == "queued" and j["attempts"] < j["max_attempts"] for j in jobs),
            "outputs": outputs, "runtime_configuration_sha256": digest(root / "config.json")}


def save(path, record):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1000)
    args = parser.parse_args()
    if not 30 <= args.timeout <= 1900:
        raise ValueError("Observation duration outside bounded range")
    root = args.runtime.resolve()
    output = args.output.resolve()
    if output.exists() or root == output or root in output.parents:
        raise ValueError("Use a new evidence output outside the runtime")
    label = "uk.lukeroyle.pdac.phase2"
    plist_path = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    config = plistlib.loads(plist_path.read_bytes())
    if config["Label"] != label or config["StartInterval"] != 900:
        raise ValueError("Unexpected scheduler identity or interval")
    if config["ProgramArguments"] != [str(root / "control"), "dispatch"]:
        raise ValueError("Scheduler does not own this runtime")
    first = launch_state(label)
    if first["fields"].get("state") != "not running":
        raise ValueError("Observe from an exited initial invocation")
    before = ledger_state(root)
    record = {"status": "observing", "started_utc": utc(), "timeout_seconds": args.timeout,
              "script_sha256": digest(Path(__file__)), "label": label,
              "plist_sha256": digest(plist_path), "interval_seconds": 900,
              "agent_manual_dispatches": 0, "agent_kickstarts": 0,
              "before": before, "samples": [first],
              "scope": "Natural timer observation and queue/output integrity; not new research analysis"}
    save(output, record)
    print(json.dumps({"status": "observing", "baseline": first}), flush=True)
    start = time.monotonic()
    next_retained = start + 60
    while time.monotonic() - start < args.timeout:
        time.sleep(2)
        current = launch_state(label)
        fields = current["fields"]
        if fields != record["samples"][-1]["fields"] or time.monotonic() >= next_retained:
            record["samples"].append(current)
            next_retained = time.monotonic() + 60
            save(output, record)
        if int(fields["runs"]) > int(first["fields"]["runs"]) and fields.get("state") == "not running":
            after = ledger_state(root)
            record.update(status="passed" if fields.get("last exit code") == "0" else "failed",
                          ended_utc=utc(), after=after,
                          unchanged_ledger_and_output=before == after,
                          plist_unchanged=digest(plist_path) == record["plist_sha256"],
                          observed_run_count_increase=int(fields["runs"]) - int(first["fields"]["runs"]),
                          new_research_attempts=after["attempt_count"] - before["attempt_count"])
            save(output, record)
            print(json.dumps({k: v for k, v in record.items() if k not in ("before", "after", "samples")}), flush=True)
            if record["status"] != "passed" or not record["plist_unchanged"]:
                raise SystemExit(1)
            return
    record.update(status="timeout_no_completed_new_cycle", ended_utc=utc())
    save(output, record)
    raise SystemExit(2)


if __name__ == "__main__":
    main()
