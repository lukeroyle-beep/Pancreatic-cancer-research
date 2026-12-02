"""Disposable successor custody and fake launchd; no production mutation."""
from contextlib import closing, nullcontext
import importlib.util
import json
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
        config = dict(cfg, source_revision=state.get("revision", REVISION))
        config["snapshot_sha256"] = {p.relative_to(fresh / "snapshot").as_posix(): digest(p) for p in (fresh / "snapshot").rglob("*") if p.is_file()}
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


RECOVERY_AUTH = "Luke explicitly authorizes at most three bounded failed commissioning recovery attempts across repaired successors, without a routine 24-hour delay."


def failed_successor(env):
    env.state["revision"] = review_upgrade.FAILED_REVIEW_REVISION
    old_policy = {k: v for k, v in review.POLICY.items() if "recovery" not in k and "commissioning" not in k}
    atomic(env.source / "review-policy.json", old_policy)
    preparation.prepare(env.old, env.new, env.source, env.state["revision"], True)
    review_upgrade.release_upgrade(env.new, "Luke explicitly authorizes this bounded review upgrade.")
    (env.new / "review.lock").touch()
    atomic(env.new / "review-transport-commissioning.json", {"fixture": "real-shaped failed transport receipt"})
    atomic(env.new / "model-status.json", {"state": "paused", "model_calls": 1})
    record_failed_review(env.new, "f" * 64)
    atomic(env.new / "reviews" / ("f" * 64) / "evidence.json", {"fixture": "immutable failed pilot packet"})
    env.state["revision"] = "c" * 40
    atomic(env.source / "review-policy.json", review.POLICY)
    return env.new, env.new.parent / "recovered"


def record_failed_review(root, identifier, authorization_id=None, diagnostic=None):
    with closing(review.connect(root)) as db, db:
        db.execute("INSERT INTO research_reviews(id,packet,created,status,reason,guard) VALUES(?,?,1,'rejected','ReviewTransportIncident','{}')", (identifier, '{}'))
        columns = {r["name"] for r in db.execute("PRAGMA table_info(research_review_attempts)")}
        for name in ("purpose", "authorization_id"):
            if name not in columns: db.execute("ALTER TABLE research_review_attempts ADD COLUMN " + name + " TEXT")
        db.execute("INSERT INTO research_review_attempts(review_id,started,deadline,outcome,kind,dispatch_started,purpose,authorization_id) VALUES(?,1,301,'ReviewTransportIncident','production',2,?,?)", (identifier, "commissioning_recovery" if authorization_id else None, authorization_id))
        if diagnostic is not None:
            db.execute("UPDATE research_review_attempts SET outcome=?,failure_diagnostic=? WHERE review_id=?", (diagnostic["subtype"], json.dumps(diagnostic), identifier))
            db.execute("UPDATE research_reviews SET reason=? WHERE id=?", (diagnostic["subtype"], identifier))
    with closing(review.connect(root)) as db:
        reason = diagnostic["code"] if diagnostic is not None else "ReviewTransportIncident"
        review._control(root, db, "held", RECOVERY_AUTH, pilot_id=identifier, reason="transport_incident:" + reason)


def recover(env, old, new, mutate=True, authorization=RECOVERY_AUTH):
    return preparation.prepare(old, new, env.source, env.state["revision"], mutate, authorization)


def test_failed_review_recovery_preserves_attempts_hold_history_and_scientific_custody(setup):
    env = setup; old, new = failed_successor(env)
    before = review_upgrade.database_identity(old, "programme.sqlite3")
    plan = recover(env, old, new, False)
    assert plan["kind"] == review_upgrade.RECOVERY_KIND and not new.exists()
    assert review_upgrade.database_identity(old, "programme.sqlite3") == before
    receipt = recover(env, old, new)
    assert review_upgrade.database_identity(new, "programme.sqlite3") == before
    assert review_upgrade.settings(old)["review_pause_generation"] == "1"
    assert review_upgrade.settings(new)["pause_reason"] == review_upgrade.TRANSFER_PAUSE
    assert read(new / "model-status.json")["model_calls"] == 1
    assert digest(new / "reviews" / ("f" * 64) / "evidence.json") == digest(old / "reviews" / ("f" * 64) / "evidence.json")
    assert review.activation_status(new)["state"] == "held"
    assert commissioning.blocked_reason(new) == "review_upgrade_not_released"
    authority = review_upgrade.recovery_authority(new)
    assert authority["maximum_recovery_dispatches"] == 3
    assert authority["failed_review_id"] == "f" * 64
    assert authority["new_config_sha256"] == digest(new / "config.json")
    assert receipt["scientific_runtime"] == str(env.old)
    review_upgrade.release_upgrade(new, "Luke authorizes release of this recovery transfer pause only.")
    assert commissioning.blocked_reason(new) is None
    assert review.activation_status(new)["state"] == "held"  # Model controller must consume separate authority.
    assert not env.schedule.exists() and env.state["bootouts"] == 1


@pytest.mark.parametrize("target", ["attempt", "history", "review", "old_receipt", "authorization", "archive", "review_artifact"])
def test_recovery_tamper_does_not_erase_failed_pilot_or_reset_allowance(setup, target):
    env = setup; old, new = failed_successor(env); receipt = recover(env, old, new)
    if target in {"attempt", "history", "review"}:
        with closing(review.connect(new)) as db, db:
            if target == "attempt": db.execute("DELETE FROM research_review_attempts")
            elif target == "history": db.execute("DELETE FROM research_review_control_history")
            else: db.execute("UPDATE research_reviews SET status='reviewed_no_action'")
    elif target == "old_receipt":
        atomic(old / "review-transport-commissioning.json", {"changed": True})
    elif target == "archive":
        atomic(new / "review-predecessor" / receipt["old_config_sha256"] / "review-preparation.json", {})
    elif target == "review_artifact":
        atomic(new / "reviews" / ("f" * 64) / "evidence.json", {})
    else:
        receipt["recovery_authorization"]["maximum_recovery_dispatches"] = 4
        atomic(new / "review-preparation.json", receipt)
    with pytest.raises(ValueError): review_upgrade.recovery_authority(new)


def test_recovery_requires_new_revision_explicit_authority_and_failed_control(setup):
    env = setup; old, new = failed_successor(env)
    with pytest.raises(ValueError, match="authorization"):
        recover(env, old, new, authorization=None)
    env.state["revision"] = review_upgrade.FAILED_REVIEW_REVISION
    with pytest.raises(ValueError, match="new revision"):
        recover(env, old, new)
    env.state["revision"] = "c" * 40
    with closing(review.connect(old)) as db, db:
        db.execute("UPDATE research_review_control SET state='active'")
    with pytest.raises(ValueError, match="held"):
        recover(env, old, new)
    assert not new.exists() and review_upgrade.settings(old)["paused"] == "0"


def test_later_recovery_successors_share_one_global_three_attempt_authority(setup):
    env = setup; old, new = failed_successor(env)
    receipt = recover(env, old, new)
    authority = receipt["recovery_authorization"]
    for number in range(1, 4):
        review_upgrade.release_upgrade(new, "Luke authorizes release of this recovery transfer pause only.")
        (new / "review.lock").touch()
        atomic(new / "review-transport-commissioning.json", {"fixture": number})
        error = review_transport.ReviewTransportHold("native_turn_error")
        error.native_error = {"code": "badRequest", "http_status": None, "will_retry": False}
        error.provider_detail = {"category": "invalid_schema", "schema_keyword": "uniqueItems"}
        record_failed_review(new, str(number) * 64, authority["authorization_id"], review_transport.safe_diagnostic(error))
        next_root = new.parent / ("recovered-" + str(number))
        env.state["revision"] = format(number + 12, "x") * 40
        if number == 3:
            with pytest.raises(ValueError, match="exhausted"):
                recover(env, new, next_root)
            assert not next_root.exists()
        else:
            with pytest.raises(ValueError, match="cannot reset"):
                recover(env, new, next_root, authorization=RECOVERY_AUTH + " New budget.")
            descendant = recover(env, new, next_root)
            assert descendant["recovery_authorization"] == authority
            assert review_upgrade.recovery_authority(next_root)["authorization_id"] == authority["authorization_id"]
            old, new = new, next_root


def test_recovery_does_not_dispose_an_unrelated_operator_review_hold(setup):
    env = setup; old, new = failed_successor(env)
    with closing(review.connect(old)) as db:
        review._control(old, db, "held", RECOVERY_AUTH, pilot_id="f" * 64, reason="operator_review_hold")
    with pytest.raises(ValueError, match="unrelated review hold"):
        recover(env, old, new)
    assert not new.exists() and review_upgrade.settings(old)["paused"] == "0"


@pytest.mark.parametrize("field,value", [("code", "arbitrary_code"), ("subtype", "ReviewTransportIncident"), ("hold_required", False), ("incident", True)])
def test_recovery_rejects_mismatched_structured_failure_binding(setup, field, value):
    env = setup; old, new = failed_successor(env)
    diagnostic = review_transport.safe_diagnostic(review_transport.ReviewTransportHold("native_turn_error"))
    diagnostic[field] = value
    with closing(review.connect(old)) as db, db:
        db.execute("UPDATE research_review_attempts SET outcome='ReviewTransportHold',failure_diagnostic=?", (json.dumps(diagnostic),))
    with closing(review.connect(old)) as db:
        review._control(old, db, "held", RECOVERY_AUTH, pilot_id="f" * 64, reason="transport_incident:native_turn_error")
    with pytest.raises(ValueError, match="diagnostic"):
        recover(env, old, new)
    assert not new.exists()


def test_review_only_successor_missing_dispatcher_plans_readonly_and_initializes_under_exclusion(setup, monkeypatch):
    env = setup; old, new = failed_successor(env)
    (old / "dispatcher.lock").unlink()
    before = review_upgrade.database_identity(old, "jobs.sqlite3")
    plan = recover(env, old, new, False)
    assert plan["dispatcher_lock_state"] == "missing_never_dispatched"
    assert not (old / "dispatcher.lock").exists() and not new.exists()
    assert review_upgrade.database_identity(old, "jobs.sqlite3") == before
    opened, original_open = [], preparation.os.open
    def checked_open(path, flags, *args, **kwargs):
        if Path(path) == old / "dispatcher.lock" and flags & preparation.os.O_CREAT:
            for lock_path in (old / "cycle.lock", old / "review.lock", env.original / "dispatcher.lock"):
                with lock_path.open("r") as stream:
                    with pytest.raises(BlockingIOError):
                        preparation.fcntl.flock(stream, preparation.fcntl.LOCK_EX | preparation.fcntl.LOCK_NB)
            opened.append(str(path))
        return original_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(preparation.os, "open", checked_open)
    receipt = recover(env, old, new)
    assert opened == [str(old / "dispatcher.lock")]
    assert receipt["dispatcher_lock_initialized"] is True
    assert (old / "dispatcher.lock").is_file()
    assert commissioning.blocked_reason(new) == "review_upgrade_not_released"
    assert review.attempt_counts(old) == review.attempt_counts(new)


@pytest.mark.parametrize("blocker", ["scheduled", "worker_changed", "symlink", "busy"])
def test_missing_or_competing_dispatcher_is_not_a_general_lock_bypass(setup, blocker):
    env = setup; old, new = failed_successor(env)
    lock = old / "dispatcher.lock"
    if blocker == "busy":
        with preparation.legacy.existing_lock(lock):
            with pytest.raises(ValueError, match="active consumer"):
                recover(env, old, new)
    else:
        lock.unlink()
        if blocker == "scheduled":
            env.schedule.write_bytes(plistlib.dumps({"Label": standing.LABEL, "ProgramArguments": standing.schedule_arguments(old)}))
            env.state["live"] = "owned"
        elif blocker == "worker_changed":
            with closing(ledger.connect(old)) as db, db:
                db.execute("UPDATE jobs SET attempts=attempts+1 WHERE state='queued'")
        else:
            lock.symlink_to(env.original / "dispatcher.lock")
        with pytest.raises(ValueError, match="dispatcher lock"):
            recover(env, old, new, False)
    assert not new.exists() and review_upgrade.settings(old)["paused"] == "0"
