"""Disposable successor custody and fake launchd; no production mutation."""
from contextlib import closing, nullcontext
import importlib.util
from pathlib import Path
import plistlib
import shutil
from types import SimpleNamespace

import pytest

from pdac import commissioning, discovery, health, ledger, review, review_transport, review_upgrade, runner, standing
from pdac.common import atomic, digest, key_for, read
from test_v2_preparation import original

SCRIPT = Path(__file__).resolve().parents[2] / "research/phase2/prepare_review_successor.py"
SPEC = importlib.util.spec_from_file_location("review_successor_fixture", SCRIPT)
preparation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preparation)
REVISION = "b" * 40
SOURCE = Path(__file__).resolve().parents[1]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    old, new, source, predecessor, v2, v3 = [tmp_path / n for n in ("old", "new", "source", "original", "v2", "v3")]
    history = original(predecessor)
    for root, reason in ((v2, "postflight_health"), (v3, "commissioning_failed")):
        root.mkdir()
        atomic(root / "config.json", {"source_revision": root.name})
        with closing(ledger.connect(root)) as db:
            ledger.setting(db, "paused", "1"); ledger.setting(db, "pause_reason", reason)
    atomic(v3 / "preparation.json", {"old_runtime": str(v2)})
    atomic(v3 / "commissioning.json", {"status": "failed_paused", "fixture": True})
    old.mkdir(); source.mkdir(); (old / "snapshot").mkdir()
    for name in review_upgrade.SCIENTIFIC_FILES:
        for base in (source, old / "snapshot"):
            target = base / name; target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, target)
    cfg = {"source_revision": review_upgrade.OLD_REVISION, "predecessor": str(predecessor),
           "mode": "real", "successor": "standing-v1", "predecessor_sha256": key_for({})}
    atomic(old / "predecessor.json", history)
    cfg["predecessor_sha256"] = digest(old / "predecessor.json")
    cfg["snapshot_sha256"] = {p.relative_to(old / "snapshot").as_posix(): digest(p) for p in (old / "snapshot").rglob("*") if p.is_file()}
    atomic(old / "config.json", cfg)
    for name in ("admissions", "results", "logs", "inputs", "submissions"):
        (old / name).mkdir()
    for name in ("cycle.lock", "dispatcher.lock", "admissions/.lock"):
        (old / name).touch()
    atomic(old / "model-status.json", {"state": "paused_fixture", "model_calls": 0})
    atomic(old / "pause-release.json", {"attestation": "retained scientific release"})
    atomic(old / "submissions/source.json", {"invented": True})
    with closing(ledger.connect(old)) as db:
        for key, value in {"paused": "0", "pause_reason": "", "released": "1", "pilot_verified": "1"}.items():
            ledger.setting(db, key, value)
        for index in range(105):
            scientific = key_for(["metadata", index])
            manifest = {"scientific_key": scientific, "fixture": index}
            atomic(old / "admissions" / (scientific + ".json"), manifest)
            spec = {"action": "source_qualification_v1", "scientific_key": scientific,
                    "manifest_sha256": key_for(manifest), "stream": "PCR-002", "priority": 3,
                    "protocol": "source-qualification-v1:fixture", "input_sha256": "f" * 64}
            key = ledger.add(db, spec)
            if index < 104:
                atomic(old / "results" / (key + ".json"), {"verified": True, "fixture": index})
                ledger.finish(db, key, "verified", output_hash=digest(old / "results" / (key + ".json")))
                with db:
                    db.execute("UPDATE jobs SET attempts=1 WHERE key=?", (key,))
                    db.execute("INSERT INTO attempts(job_key,started,ended,outcome,elapsed) VALUES(?,1,2,'verified',1)", (key,))
                verified_key = key
    with closing(discovery.connect(old)) as db, db:
        db.execute("INSERT INTO settings VALUES('next_discovery','123')")
        db.execute("INSERT INTO searches(key,stream,cursor,next_due,coverage,lane) VALUES('PCR-002:recent','PCR-002','retain-me',123,'partial','recent')")
    atomic(old / "preparation.json", {"old_runtime": str(v3)})
    disposition = {"fixture": "accepted scientific pilot"}
    atomic(old / "commissioning.json", {"schema_version": 1, "status": "accepted_paused",
        "source_revision": review_upgrade.OLD_REVISION, "preparation_sha256": digest(old / "preparation.json"),
        "disposition": disposition, "disposition_sha256": key_for(disposition),
        "cycle": {"source_revision": review_upgrade.OLD_REVISION, "worker": {"key": verified_key, "status": "verified", "post_health": True}}})
    atomic(old / "cutover.json", {"new_registered": True, "fixture": True})
    atomic(old / "recovery-predecessor/retained/commissioning.json", {"fixture": "retained failed v3 receipt"})
    schedule = tmp_path / "standing.plist"
    schedule.write_bytes(plistlib.dumps({"Label": standing.LABEL, "ProgramArguments": [str(old / "control"), "scheduled-cycle"]}))
    state = {"live": "owned", "bootouts": 0}
    def bootout(args, **kwargs):
        assert args[:2] == ["launchctl", "bootout"]
        state.update(live="absent", bootouts=state["bootouts"] + 1)
        return SimpleNamespace(returncode=0)
    def verify(root, **kwargs):
        config = read(root / "config.json")
        if (root / "snapshot").exists():
            actual = {p.relative_to(root / "snapshot").as_posix(): digest(p) for p in (root / "snapshot").rglob("*") if p.is_file()}
            assert actual == config["snapshot_sha256"]
        return config
    def initialize(fresh, requested_source, mode, previous):
        assert (requested_source, mode, previous) == (source, "real", predecessor)
        fresh.mkdir(exist_ok=False); shutil.copytree(source, fresh / "snapshot")
        config = dict(cfg, source_revision=REVISION)
        atomic(fresh / "config.json", config); atomic(fresh / "predecessor.json", history)
        atomic(fresh / "model-status.json", {"state": "paused_fixture", "model_calls": 0})
        for name in ("cycle.lock", "dispatcher.lock"): (fresh / name).touch()
        with closing(ledger.connect(fresh)) as db:
            ledger.setting(db, "paused", "1"); ledger.setting(db, "released", "0")
        with closing(discovery.connect(fresh)): pass
    monkeypatch.setattr(preparation.legacy, "source_identity", lambda *_: REVISION)
    monkeypatch.setattr(runner, "verify_snapshot", verify)
    monkeypatch.setattr(runner, "initialize", initialize)
    monkeypatch.setattr(standing, "lifecycle_lock", lambda: nullcontext())
    monkeypatch.setattr(standing, "schedule_path", lambda label: schedule if label == standing.LABEL else tmp_path / "absent-original.plist")
    monkeypatch.setattr(standing, "launch_state", lambda label, args: state["live"] if label == standing.LABEL else "absent")
    monkeypatch.setattr(preparation.subprocess, "run", bootout)
    monkeypatch.setattr(health, "probe", lambda *_: {"healthy": True})
    return SimpleNamespace(old=old, new=new, source=source, original=predecessor, v2=v2, v3=v3, state=state, schedule=schedule)


def prepare(env, mutate=True):
    return preparation.prepare(env.old, env.new, env.source, REVISION, mutate)


def test_read_only_plan_preserves_active_worker_and_schedule(setup):
    env = setup
    before = digest(env.old / "jobs.sqlite3")
    plan = prepare(env, False)
    assert plan["status"] == "plan_only" and plan["old_jobs"]["states"] == {"queued": 1, "verified": 104}
    assert digest(env.old / "jobs.sqlite3") == before
    assert env.state["bootouts"] == 0 and not env.new.exists()


def test_prepare_preserves_105_jobs_all_attempts_cursors_and_history(setup):
    env = setup
    receipt = prepare(env)
    assert receipt["status"] == "prepared_paused" and env.state["bootouts"] == 1
    assert not env.schedule.exists()
    assert review_upgrade.settings(env.old)["pause_reason"] == review_upgrade.TRANSFER_PAUSE
    assert review_upgrade.settings(env.new)["pause_reason"] == review_upgrade.TRANSFER_PAUSE
    assert commissioning.blocked_reason(env.new) == "review_upgrade_not_released"
    assert not (env.new / "commissioning.json").exists()
    assert preparation._jobs(env.new) == preparation._jobs(env.old)
    assert review_upgrade.database_identity(env.new, "programme.sqlite3") == review_upgrade.database_identity(env.old, "programme.sqlite3")
    assert review_upgrade.settings(env.v2)["pause_reason"] == "postflight_health"
    assert review_upgrade.settings(env.v3)["pause_reason"] == "commissioning_failed"
    assert review_upgrade.settings(env.original)["pause_reason"] == "operator_pause"
    with pytest.raises(ValueError, match="fresh"):
        prepare(env)


@pytest.mark.parametrize("target", ["old_receipt", "archive_receipt", "held_worker", "new_config", "new_protocol", "old_ledger", "historical_marker", "recovery_archive"])
def test_custody_tampering_keeps_upgrade_blocked(setup, target):
    env = setup; receipt = prepare(env)
    if target == "old_receipt": atomic(env.old / "commissioning.json", {"status": "accepted_paused"})
    elif target == "archive_receipt": atomic(env.new / "review-predecessor" / receipt["old_config_sha256"] / "commissioning.json", {})
    elif target == "held_worker":
        with closing(ledger.connect(env.v2)) as db: ledger.setting(db, "paused", "0")
    elif target == "new_config":
        cfg = read(env.new / "config.json"); cfg["source_revision"] = "c" * 40; atomic(env.new / "config.json", cfg)
    elif target == "new_protocol":
        (env.new / "snapshot/protocols.json").write_bytes(b"{}")
    elif target == "historical_marker":
        atomic(env.v3 / "commissioning.json", {"status": "accepted_paused"})
    elif target == "recovery_archive":
        atomic(env.new / "recovery-predecessor/retained/commissioning.json", {})
    else:
        with closing(ledger.connect(env.old)) as db, db: db.execute("UPDATE jobs SET attempts=attempts+1")
    with pytest.raises((ValueError, AssertionError)):
        review_upgrade.validate_inheritance(env.new)


def test_transfer_release_is_one_use_health_gated_and_does_not_activate_model(setup, monkeypatch):
    env = setup; prepare(env)
    monkeypatch.setattr(health, "probe", lambda *_: {"healthy": False})
    with pytest.raises(ValueError, match="health"):
        review_upgrade.release_upgrade(env.new, "Luke explicitly authorizes this bounded review upgrade.")
    assert not (env.new / "review-upgrade-release.json").exists()
    monkeypatch.setattr(health, "probe", lambda *_: {"healthy": True})
    result = review_upgrade.release_upgrade(env.new, "Luke explicitly authorizes this bounded review upgrade.")
    assert result["status"] == "released_for_review_pilot" and not result["schedule_installed"]
    assert commissioning.blocked_reason(env.new) is None
    assert review_upgrade.settings(env.new)["paused"] == "0"
    assert review_upgrade.settings(env.old)["paused"] == "1"
    assert review.activation_status(env.new)["state"] == "awaiting_commissioning"
    with pytest.raises(ValueError, match="consumed"):
        review_upgrade.release_upgrade(env.new, "Luke explicitly authorizes this bounded review upgrade.")
    with pytest.raises(ValueError, match="production review pilot"):
        review_upgrade.activation_evidence(env.new)


def test_existing_health_hold_and_foreign_scheduler_cannot_be_disposed(setup):
    env = setup
    env.state["live"] = "foreign"
    with pytest.raises(ValueError, match="ownership"): prepare(env)
    env.state["live"] = "owned"
    with closing(ledger.connect(env.old)) as db:
        ledger.setting(db, "paused", "1"); ledger.setting(db, "pause_reason", "postflight_health")
    with pytest.raises(ValueError, match="existing hold"): prepare(env)
    assert env.state["bootouts"] == 0 and not env.new.exists()


def test_interrupted_clone_leaves_old_paused_and_new_held(setup, monkeypatch):
    env = setup
    monkeypatch.setattr(preparation.legacy.custody, "clone_database", lambda *_: (_ for _ in ()).throw(OSError("fixture clone failure")))
    with pytest.raises(OSError, match="clone failure"): prepare(env)
    assert env.state["live"] == "absent"
    assert review_upgrade.settings(env.old)["pause_reason"] == review_upgrade.TRANSFER_PAUSE
    assert commissioning.blocked_reason(env.new) == "review_upgrade_custody_invalid"
    assert read(env.new / "review-preparation.json")["status"] == "preparation_incomplete"


def test_direct_python_launcher_keeps_protected_data_and_uses_standard_preexec_paths(tmp_path, monkeypatch):
    home = tmp_path / "home"; home.mkdir()
    root = home / "Documents" / "Research" / "runtime"; root.mkdir(parents=True)
    config = {"launch_protocol": "python-entry-v1", "python": str(home / "Research/env/bin/python")}
    atomic(root / "config.json", config)
    monkeypatch.setattr(Path, "home", lambda: home)
    args = standing.schedule_arguments(root)
    assert args == [config["python"], "-B", str(root / "snapshot/control.py"), "--root", str(root), "scheduled-cycle"]
    plist = standing.schedule_definition(root)
    assert plist["ProgramArguments"] == args
    assert Path(plist["WorkingDirectory"]).is_relative_to(home / "Library/Logs/PDAC")
    assert Path(plist["StandardOutPath"]).parent == Path(plist["WorkingDirectory"])
    assert Path(plist["StandardErrorPath"]).parent == Path(plist["WorkingDirectory"])
    assert plist["RunAtLoad"] is False and plist["StartInterval"] == 900
    assert not Path(plist["WorkingDirectory"]).exists()  # definition is read-only
    assert (root / "config.json").exists()  # no research data migration
    atomic(root / "config.json", {"python": config["python"]})
    assert standing.schedule_arguments(root) == [str(root / "control"), "scheduled-cycle"]
    assert standing.schedule_definition(root)["WorkingDirectory"] == str(root)


def test_unknown_launcher_and_redirected_standard_log_directory_fail_closed(tmp_path, monkeypatch):
    root = tmp_path / "runtime"; root.mkdir()
    atomic(root / "config.json", {"launch_protocol": "unreviewed", "python": "/usr/bin/python3"})
    with pytest.raises(ValueError, match="unrecognised"):
        standing.schedule_arguments(root)
    home = tmp_path / "home"; (home / "Library/Logs").mkdir(parents=True)
    redirected = tmp_path / "redirected"; redirected.mkdir()
    (home / "Library/Logs/PDAC").symlink_to(redirected, target_is_directory=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    atomic(root / "config.json", {"launch_protocol": "python-entry-v1", "python": "/usr/bin/python3"})
    with pytest.raises(ValueError, match="symlink"):
        standing.schedule_definition(root)


def test_activation_requires_current_transport_even_after_pilot_passed(setup, monkeypatch):
    env = setup; prepare(env)
    review_upgrade.release_upgrade(env.new, "Luke explicitly authorizes this bounded review upgrade.")
    monkeypatch.setattr(review, "activation_status", lambda root: {
        "state": "active", "pilot_id": "fixture-pilot", "config_sha256": digest(root / "config.json")})
    monkeypatch.setattr(review_transport, "production_admission", lambda _root: {"status": "blocked_capabilities"})
    with pytest.raises(ValueError, match="transport changed"):
        review_upgrade.activation_evidence(env.new)
    monkeypatch.setattr(review_transport, "production_admission", lambda _root: {"status": "ready"})
    evidence = review_upgrade.activation_evidence(env.new)
    assert evidence["kind"] == "inherited_scientific_custody_and_new_review_pilot"
    assert evidence["scientific_rerun"] is False
    assert evidence["scientific_source_revision"] == review_upgrade.OLD_REVISION
