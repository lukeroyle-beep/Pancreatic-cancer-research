#!/usr/bin/env python3
"""Prepare a fresh review successor, preserving all scientific custody.

The default is read-only. --prepare stops the exactly owned v4 timer, records a
transfer pause, and copies its ledgers/evidence to a fresh frozen revision. It
never releases a pause, calls a model, dispatches a job or installs a schedule.
"""
import argparse
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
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
legacy.custody.EVIDENCE_DIRS += ("recovery-predecessor",)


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


def inspect(old, new, source, expected):
    old, new, source = [Path(p).absolute() for p in (old, new, source)]
    if any(p.resolve() != p for p in (old, new, source)) or new.exists() or old in new.parents or new in old.parents or source in new.parents:
        raise ValueError("fresh separate canonical runtime required")
    legacy.source_identity(source, expected)
    cfg = runner.verify_snapshot(old)
    if cfg.get("source_revision") != review_upgrade.OLD_REVISION or cfg.get("mode") != "real" or cfg.get("successor") != "standing-v1":
        raise ValueError("only exact accepted v4 can transfer")
    before = _jobs(old)
    if (before["settings"].get("paused") != "0" or before["settings"].get("pause_reason") != ""
            or before["settings"].get("released") != "1" or before["settings"].get("pilot_verified") != "1"):
        raise ValueError("active accepted worker required; never dispose of an existing hold")
    from pdac import commissioning
    if commissioning.blocked_reason(old): raise ValueError("scientific commissioning is not accepted")
    accepted = read(old / "commissioning.json")
    if accepted.get("source_revision") != review_upgrade.OLD_REVISION or accepted.get("status") != "accepted_paused":
        raise ValueError("exact accepted v4 commissioning required")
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
    return {"schema_version": 1, "kind": "review-successor-v1", "status": "plan_only",
            "old_runtime": str(old), "old_revision": cfg["source_revision"],
            "old_config_sha256": digest(old / "config.json"), "old_settings_before": before["settings"],
            "old_jobs": before, "old_programme_sha256": programme_hash,
            "new_runtime": str(new), "new_revision": expected,
            "original_custody": original, "retained_holds": _holds(old, cfg),
            "scientific_files": scientific, "scientific_protocol_changed": False,
            "history_files": {name: digest(old / name) for name in ("config.json", "predecessor.json", "preparation.json", "commissioning.json", "cutover.json")},
            "preserved_files": legacy.custody.tree_manifest(old),
            "schedule_state": live, "saved_schedule": saved,
            "new_attempts": 0, "model_calls": 0}


def prepare(old, new, source, expected, mutate=False):
    old, new, source = [Path(p).absolute() for p in (old, new, source)]
    inspect(old, new, source, expected)
    if not mutate:
        with legacy.existing_lock(old / "cycle.lock"), legacy.existing_lock(old / "dispatcher.lock"):
            return inspect(old, new, source, expected)
    with standing.lifecycle_lock(), legacy.existing_lock(old / "cycle.lock"), legacy.existing_lock(old / "dispatcher.lock"):
        plan = inspect(old, new, source, expected)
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
    args = parser.parse_args()
    print(json.dumps(prepare(args.old_root, args.new_root, args.source_phase2, args.expected_revision, args.prepare), indent=2, sort_keys=True))


if __name__ == "__main__": main()
