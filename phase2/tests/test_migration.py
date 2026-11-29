"""Exercise the one-off standing migration without a live runtime or launchd."""
from contextlib import closing, nullcontext
import importlib.util
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from pdac import discovery, ledger
from pdac.common import atomic, digest, key_for, read

SCRIPT = Path(__file__).resolve().parents[2] / "research/phase2/evidence/standing-20261129/migrate_successor.py"
SPEC = importlib.util.spec_from_file_location("migration_fixture", SCRIPT)
migration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(migration)


def pilot(root):
    root.mkdir()
    for name in ("admissions", "inputs", "results", "logs"):
        (root / name).mkdir()
    for name in ("cycle.lock", "dispatcher.lock", "active.json", "admissions/.lock"):
        (root / name).touch()
    (root / "logs/old.log").write_text("invented pilot log")
    (root / "inputs/retained.blob").write_bytes(b"fixture evidence")
    atomic(root / "model-status.json", {"model_calls": 0})
    atomic(root / "pause-release.json", {"attestation": "fixture authorisation"})
    atomic(root / "predecessor.json", {"root": "/fixture/original", "jobs": []})
    config = {"source_revision": migration.OLD_REVISION, "predecessor": "/fixture/original", "mode": "real",
              "successor": "standing-v1", "snapshot_sha256": {"control.py": "fixture"},
              "predecessor_sha256": digest(root / "predecessor.json")}
    atomic(root / "config.json", config)
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "1")
        ledger.setting(db, "released", "1")
        for state in ("verified", "queued"):
            scientific_key = key_for({"state": state})
            manifest = {"scientific_key": scientific_key, "synthetic": True}
            atomic(root / "admissions" / (scientific_key + ".json"), manifest)
            spec = {"action": "source_qualification_v1", "scientific_key": scientific_key,
                    "manifest_sha256": key_for(manifest), "stream": "PCR-001", "protocol": "fixture", "priority": 1}
            key = ledger.add(db, spec)
            if state == "verified":
                result = root / "results" / (key + ".json")
                atomic(result, {"verified": True})
                ledger.finish(db, key, "verified", output_hash=digest(result))
                with db:
                    db.execute("UPDATE jobs SET attempts=1 WHERE key=?", (key,))
                    db.execute("INSERT INTO attempts(job_key,started,ended,outcome,elapsed) VALUES(?,1,2,'verified',1)", (key,))
    with closing(discovery.connect(root)) as db, db:
        db.execute("INSERT INTO settings VALUES('next_discovery','99')")
        db.execute("""INSERT INTO searches(key,stream,cursor,next_due,coverage,lane)
                    VALUES('PCR-001:recent','PCR-001','*',99,'partial','recent')""")
        db.execute("INSERT INTO faults(observed,component,reason) VALUES(1,'search','fixture fault')")
    return config


def backups(tmp_path):
    old, new, source = [tmp_path / name for name in ("old", "new", "source")]
    config = pilot(old)
    source.mkdir()
    new_cfg = dict(config, source_revision="fixture-new", snapshot_sha256={"control.py": "fixed fixture"})

    def initialize(fresh, requested_source, mode, predecessor):
        assert (requested_source, mode, predecessor) == (source, "real", Path(config["predecessor"]))
        fresh.mkdir()
        atomic(fresh / "config.json", new_cfg)
        atomic(fresh / "predecessor.json", read(old / "predecessor.json"))
        atomic(fresh / "model-status.json", {"model_calls": 0, "telemetry": "placeholder"})
        with closing(ledger.connect(fresh)), closing(discovery.connect(fresh)):
            pass

    return old, new, source, initialize


def test_migration_preserves_jobs_attempts_manifests_and_cursors(tmp_path):
    old, new, source, initialize = backups(tmp_path)
    with patch.object(migration.standing, "lifecycle_lock", return_value=nullcontext()), \
            patch.object(migration.standing, "launch_state", return_value="absent"), \
            patch.object(migration.standing, "load_schedule", return_value=None), \
            patch.object(migration.standing, "check_predecessor", return_value=Path("/fixture/original")), \
            patch.object(migration.runner, "verify_snapshot", side_effect=lambda root: read(root / "config.json")), \
            patch.object(migration.runner, "initialize", side_effect=initialize), \
            patch.object(migration.subprocess, "run", return_value=SimpleNamespace(stdout="fixture-new\n")):
        receipt = migration.migrate(old, new, source)
    assert receipt["jobs"]["states"] == {"queued": 1, "verified": 1}
    assert receipt["jobs"]["attempts"] == 1
    assert receipt["new_attempts"] == 0 and receipt["new_paused"] and receipt["old_paused"]
    assert receipt["new_revision"] == "fixture-new"
    assert receipt["rollback_runtime"] == "/fixture/original"
    assert migration.tree_manifest(old) == migration.tree_manifest(new)
    assert not (new / "active.json").exists()
    assert not (new / "cycle.lock").exists()
    assert not (new / "admissions/.lock").exists()
    for root, due in ((old, 99), (new, 0)):
        with closing(sqlite3.connect(root / "programme.sqlite3")) as db:
            assert db.execute("SELECT cursor,next_due,coverage FROM searches").fetchone() == ("*", due, "partial")
            assert db.execute("SELECT reason FROM faults").fetchone() == ("fixture fault",)
            assert db.execute("SELECT value FROM settings WHERE key='next_discovery'").fetchone() == (str(due),)


def test_migration_rejects_unknown_schedule_without_creating_runtime(tmp_path):
    old, new, source, _ = backups(tmp_path)
    with patch.object(migration.standing, "lifecycle_lock", return_value=nullcontext()), \
            patch.object(migration.standing, "launch_state", return_value="unknown"), \
            patch.object(migration.subprocess, "run", return_value=SimpleNamespace(stdout="fixture-new\n")), \
            patch.object(migration.runner, "initialize") as initialize:
        with pytest.raises(ValueError, match="must be confirmed absent"):
            migration.migrate(old, new, source)
    initialize.assert_not_called()
    assert not new.exists()


@pytest.mark.parametrize(("sql", "reason"), [
    ("UPDATE searches SET cursor='noninitial'", "noninitial search cursor"),
    ("INSERT INTO search_windows(key,cursor) VALUES('fixture','noninitial')", "noninitial search cursor"),
    ("INSERT INTO search_pages(window_key,request_cursor,response_sha) VALUES('fixture','*','fixture')", "recorded search pages"),
])
def test_migration_refuses_incompatible_search_progress_before_init(tmp_path, sql, reason):
    old, new, source, _ = backups(tmp_path)
    with closing(sqlite3.connect(old / "programme.sqlite3")) as db, db:
        db.execute(sql)
    with patch.object(migration.standing, "lifecycle_lock", return_value=nullcontext()), \
            patch.object(migration.standing, "launch_state", return_value="absent"), \
            patch.object(migration.standing, "load_schedule", return_value=None), \
            patch.object(migration.standing, "check_predecessor", return_value=Path("/fixture/original")), \
            patch.object(migration.runner, "verify_snapshot", side_effect=lambda root: read(root / "config.json")), \
            patch.object(migration.runner, "initialize") as initialize, \
            patch.object(migration.subprocess, "run", return_value=SimpleNamespace(stdout="fixture-new\n")):
        with pytest.raises(ValueError, match=reason):
            migration.migrate(old, new, source)
    initialize.assert_not_called()
    assert not new.exists()


def test_migration_refuses_unfinished_attempt(tmp_path):
    old, _, _, _ = backups(tmp_path)
    with closing(sqlite3.connect(old / "jobs.sqlite3")) as db, db:
        db.execute("UPDATE attempts SET ended=NULL")
        with pytest.raises(ValueError, match="unreconciled attempt"):
            migration.check_jobs(old, db)
