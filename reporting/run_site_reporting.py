#!/usr/bin/env python3
"""Read-only, deterministic Site reporting. Never dispatches research or review.

An outbox keeps the original observation on retry. A matching logical evidence
fingerprint cannot acquire a newer timestamp merely because reporting ran again.
The only network destination is enforced by upload_worker_status.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile

import export_worker_status as exporter
import upload_worker_status as uploader


class ReportingFailure(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def canonical(value):
    value = copy.deepcopy(value)
    if isinstance(value, dict) and isinstance(value.get("jobs"), list):
        value["jobs"] = sorted(value["jobs"], key=lambda job: job["id"])
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def evidence_fingerprint(report):
    body = copy.deepcopy(report)
    for key in ("observed_at", "observed_london"):
        body.pop(key, None)
    # A timer wake or instantaneous invocation count is not new research or
    # operational evidence. Dated health/cycle/review receipts remain included.
    for key in ("timer_launches", "active_invocations"):
        body.get("worker", {}).pop(key, None)
    return hashlib.sha256(canonical(body)).hexdigest()


def atomic_json(path, value):
    fd, name = tempfile.mkstemp(prefix=".report-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def load(path):
    return json.loads(path.read_text()) if path.exists() else None


def reconcile(report, state_dir, upload):
    """Publish only independently verified, changed evidence; retry stable bytes."""
    # Validation before any outbox write, not only inside a network function.
    report = uploader.canonical_snapshot(report)
    digest = evidence_fingerprint(report)
    last = load(state_dir / "last-good.json")
    pending = load(state_dir / "pending.json")
    if last:
        last = uploader.canonical_snapshot(last)
        if datetime.fromisoformat(report["observed_at"].replace("Z", "+00:00")) < datetime.fromisoformat(last["observed_at"].replace("Z", "+00:00")):
            raise ValueError("older observation refused")
        if evidence_fingerprint(last) == digest:
            return {"ok": True, "status": "unchanged", "observed_at": last["observed_at"], "readback_verified": False}
    if pending:
        pending = uploader.canonical_snapshot(pending)
        if evidence_fingerprint(pending) == digest:
            report = pending
        elif datetime.fromisoformat(report["observed_at"].replace("Z", "+00:00")) <= datetime.fromisoformat(pending["observed_at"].replace("Z", "+00:00")):
            raise ValueError("older or conflicting pending observation refused")
    atomic_json(state_dir / "pending.json", report)
    receipt = upload(report)
    if (receipt.get("ok") is not True or receipt.get("readback_verified") is not True
            or receipt.get("observed_at") != report["observed_at"]
            or receipt.get("snapshot_sha256") != hashlib.sha256(canonical(report)).hexdigest()):
        raise ReportingFailure(receipt.get("reason", "authenticated_readback_required"))
    atomic_json(state_dir / "last-good.json", report)
    (state_dir / "pending.json").unlink(missing_ok=True)
    return {"ok": True, "status": "published", "observed_at": report["observed_at"],
            "snapshot_sha256": hashlib.sha256(canonical(report)).hexdigest(),
            "evidence_sha256": digest, "readback_verified": True}


def run(root, state_dir, source_revision, trigger):
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if state_dir.is_symlink() or state_dir.stat().st_uid != os.getuid() or state_dir.stat().st_mode & 0o077:
        raise ValueError("private reporting directory required")
    with (state_dir / "reporting.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"ok": True, "status": "reporter_already_active"}
        try:
            manifest = state_dir / "manifest.json"
            if trigger == "scheduled-cycle" and not manifest.is_file():
                raise ValueError("scheduled reporter requires verified launcher manifest")
            raw = exporter.capture(root, reporting_manifest=manifest if manifest.is_file() else None)
            report = exporter.sanitize(raw, source_revision)
            if report["counts"]["running_jobs"] or report["worker"]["active_invocations"] not in (0, None):
                raise ValueError("worker still active; retain previous report")
            result = reconcile(report, state_dir, uploader.upload_report)
        except Exception as exc:
            # No source text, paths, model output, HTTP content or credentials.
            result = {"ok": False, "status": "last_good_retained", "error_type": type(exc).__name__}
            if isinstance(exc, ReportingFailure):
                result["reason"] = exc.reason
        result.update({"trigger": trigger, "reporting_attempt_at": datetime.now(timezone.utc).isoformat()})
        atomic_json(state_dir / "last-attempt.json", result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--trigger", choices=("controlled-reporting-only", "scheduled-cycle"), required=True)
    args = parser.parse_args()
    try:
        result = run(args.root, args.state_dir, args.source_revision, args.trigger)
    except Exception as exc:
        result = {"ok": False, "status": "last_good_retained", "error_type": type(exc).__name__}
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
