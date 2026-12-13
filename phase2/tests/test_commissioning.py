"""Synthetic commissioning fixtures; no production runtime, network or launchd."""
from contextlib import closing
from contextvars import Context
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys

import pytest

from pdac import commissioning as c, ledger, runner, standing
from pdac.common import atomic, digest, key_for, read


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    old, root, predecessor = (tmp_path / name for name in ("v2", "next", "original"))
    schedules = tmp_path / "schedules"
    schedules.mkdir()
    for runtime in (old, root, predecessor):
        runtime.mkdir()
        (runtime / "results").mkdir()
        (runtime / "cycle.lock").touch()
        (runtime / "dispatcher.lock").touch()
        with closing(ledger.connect(runtime)) as db:
            ledger.setting(db, "paused", "1")
            ledger.setting(db, "released", "1")
            ledger.setting(db, "pause_reason", "operator_pause" if runtime == predecessor else "postflight_health")
        atomic(runtime / "config.json", {"source_revision": "b" * 40 if runtime == root else "a" * 40,
               "mode": "real", "successor": "standing-v1", "predecessor": str(predecessor)})
    with closing(ledger.connect(old)) as db:
        key = ledger.add(db, {"stream": "PCR-004", "protocol": "source-qualification-v1:" + "c" * 64,
                             "action": "source_qualification_v1", "priority": 0})
    for runtime in (old, root):
        with sqlite3.connect(runtime / "programme.sqlite3") as db:
            db.execute("CREATE TABLE searches (cursor TEXT)")
            db.execute("INSERT INTO searches VALUES ('successful-page-2')")
        atomic(runtime / "model-status.json", {"state": "paused_unprotected_subscription_reserve", "model_calls": 0})
    with closing(c.readonly(old)) as origin, sqlite3.connect(root / "jobs.sqlite3") as destination:
        origin.backup(destination)
    prep = {"schema_version": 1, "status": "prepared_paused", "old_runtime": str(old),
            "old_revision": "a" * 40, "old_config_sha256": digest(old / "config.json"),
            "old_pause_settings": c.settings(old), "new_runtime": str(root), "new_revision": "b" * 40,
            "new_config_sha256": digest(root / "config.json"), "predecessor_root": str(predecessor),
            "predecessor_config_sha256": digest(predecessor / "config.json"),
            "predecessor_pause_settings": c.settings(predecessor), "both_schedules_absent": True,
            "new_attempts": 0, "model_calls": 0, "evidence_sha256": {"model-status.json": digest(old / "model-status.json")},
            "databases": {}}
    for name in ("jobs.sqlite3", "programme.sqlite3"):
        with closing(c.readonly(old, name)) as db:
            prep["databases"][name] = {"logical_sha256": c.logical_digest(db)}
    atomic(root / "preparation.json", prep)
    disposition = {"schema_version": 1, "decision": c.DECISION, "authorized_by": "Luke",
                   "preparation_sha256": digest(root / "preparation.json"),
                   "old_runtime": str(old), "old_revision": prep["old_revision"],
                   "old_config_sha256": prep["old_config_sha256"],
                   "old_pause_settings_sha256": key_for(prep["old_pause_settings"]),
                   "new_runtime": str(root), "new_revision": prep["new_revision"],
                   "new_config_sha256": prep["new_config_sha256"],
                   "attestation": "SYNTHETIC FIXTURE ONLY; this is not an owner authorization."}
    monkeypatch.setattr(runner, "verify_snapshot", lambda path, **_: read(path / "config.json"))
    monkeypatch.setattr(standing, "check_predecessor", lambda _: predecessor)
    monkeypatch.setattr(standing, "schedule_path", lambda label: schedules / (label + ".plist"))
    monkeypatch.setattr(standing, "launch_state", lambda *_: "absent")
    monkeypatch.setattr(standing, "install", lambda *_: pytest.fail("commissioning must never activate"))
    monkeypatch.setattr(standing, "bootstrap", lambda *_: pytest.fail("commissioning must never register"))
    return root, old, predecessor, disposition, key


def successful_cycle(root, fd, **_):
    assert fd is not None
    # A real-shaped fixture is now held even before ordinary cycle locking.
    assert standing.cycle(root) == {"status": "paused", "reason": runner.restart_safety.HOLD_REASON}
    # A different call context cannot use the temporary open interval.
    with pytest.raises(ValueError, match="commissioning hold"):
        Context().run(runner.resume, root)
    with closing(ledger.connect(root)) as db:
        c.metadata_claim_only(root, db)
        row = ledger.claim(db)
        atomic(root / "results" / (row["key"] + ".json"), {"verified": True, "fixture_only": True})
        ledger.finish(db, row["key"], "verified", output_hash=digest(root / "results" / (row["key"] + ".json")))
    return {"status": "completed", "source_revision": "b" * 40,
            "discovery": {"searches": [{"sha256": "fixture-search"}]},
            "worker": {"status": "verified", "post_health": True, "key": row["key"]}}


def test_one_use_success_is_paused_and_preserves_other_holds(prepared, monkeypatch):
    root, old, predecessor, disposition, _ = prepared
    prior = (c.settings(old), c.settings(predecessor))
    monkeypatch.setattr(standing, "_cycle_locked", successful_cycle)
    result = c.commission(root, disposition)
    assert result["status"] == "accepted_paused"
    assert result["selected_job"]["key"] == result["cycle"]["worker"]["key"]
    assert c.settings(root)["paused"] == "1"
    assert c.settings(root)["pause_reason"] == "commissioning_verified_pending_activation"
    assert (c.settings(old), c.settings(predecessor)) == prior
    with pytest.raises(ValueError, match="already consumed"):
        c.commission(root, disposition)
    with closing(c.readonly(root)) as db:
        assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == 1


def test_bounded_partial_coverage_does_not_discard_a_verified_pilot(prepared, monkeypatch):
    root, old, predecessor, disposition, _ = prepared
    historical = read(Path(__file__).parents[2] /
        "research/phase2/evidence/commissioning-20261202/cycle-152.json")
    prior = (c.settings(old), c.settings(predecessor))

    def partial(*args, **kwargs):
        verified = successful_cycle(*args, **kwargs)
        # Retained public coverage receipt only; worker claim/output is synthetic.
        return dict(historical, source_revision=verified["source_revision"],
                    worker=verified["worker"])

    monkeypatch.setattr(standing, "_cycle_locked", partial)
    result = c.commission(root, disposition)
    assert result["status"] == "accepted_paused"
    assert result["cycle"]["status"] == "partial"  # Coverage is never relabelled.
    assert c.settings(root)["paused"] == "1"
    assert (c.settings(old), c.settings(predecessor)) == prior
    with closing(c.readonly(root)) as db:
        assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == 1


@pytest.mark.parametrize("hold", ["operator_pause", "postflight_health",
                                  "process_group_cleanup_failed", "integrity_failure"])
def test_pause_after_verified_return_still_blocks_release(prepared, monkeypatch, hold):
    root, _, _, disposition, _ = prepared

    def late_pause(*args, **kwargs):
        result = successful_cycle(*args, **kwargs)
        runner.pause(root, hold)
        return result

    monkeypatch.setattr(standing, "_cycle_locked", late_pause)
    assert c.commission(root, disposition)["status"] == "failed_paused"
    assert c.settings(root)["pause_reason"] == hold
    with pytest.raises(ValueError, match="commissioning hold"):
        runner.resume(root)


@pytest.mark.parametrize("prep_state", ["valid", "malformed", "symlink"])
def test_preparation_itself_blocks_ordinary_resume_and_dispatch(prepared, prep_state):
    root, _, _, _, _ = prepared
    if prep_state == "malformed":
        (root / "preparation.json").write_text("not json")
    elif prep_state == "symlink":
        saved = root / "preparation-original.json"
        (root / "preparation.json").rename(saved)
        (root / "preparation.json").symlink_to(saved)
    before = c.settings(root)
    with pytest.raises(ValueError, match="commissioning hold"):
        runner.resume(root)
    assert c.settings(root) == before
    assert standing.cycle(root)["status"] == "paused"
    assert runner.dispatch(root)["status"] == "paused"


@pytest.mark.parametrize("status", ["operationally_deferred", "operational_fault", "partial", "busy"])
def test_nonaccepted_pilot_has_no_retry_or_ordinary_resume(prepared, monkeypatch, status):
    root, _, _, disposition, _ = prepared
    monkeypatch.setattr(standing, "_cycle_locked", lambda *_args, **_kwargs: {"status": status})
    assert c.commission(root, disposition)["status"] == "failed_paused"
    assert c.settings(root)["paused"] == "1"
    with pytest.raises(ValueError, match="commissioning hold"):
        runner.resume(root)
    assert runner.dispatch(root)["status"] == "paused"


def test_interrupt_retains_failure_and_specific_hold(prepared, monkeypatch):
    root, _, _, disposition, _ = prepared
    def interrupted(*_args, **_kwargs):
        runner.pause(root, "process_group_cleanup_failed")
        raise KeyboardInterrupt()
    monkeypatch.setattr(standing, "_cycle_locked", interrupted)
    with pytest.raises(KeyboardInterrupt):
        c.commission(root, disposition)
    assert read(root / c.RECEIPT)["failure_class"] == "KeyboardInterrupt"
    assert c.settings(root)["pause_reason"] == "process_group_cleanup_failed"


@pytest.mark.parametrize("changed", ["disposition", "fixture", "old_pause", "schedule"])
def test_identity_hold_and_mode_errors_precede_mutation(prepared, monkeypatch, changed):
    root, old, _, disposition, _ = prepared
    if changed == "disposition":
        disposition["new_revision"] = "d" * 40
    elif changed == "fixture":
        cfg = read(root / "config.json"); cfg["mode"] = "fixture"; atomic(root / "config.json", cfg)
    elif changed == "old_pause":
        runner.pause(old, "operator_pause")
    else:
        monkeypatch.setattr(standing, "launch_state", lambda *_: "unknown")
    before = (c.settings(root), c.settings(old), digest(root / "jobs.sqlite3"))
    with pytest.raises(ValueError):
        c.commission(root, disposition)
    assert not (root / c.RECEIPT).exists()
    assert (c.settings(root), c.settings(old), digest(root / "jobs.sqlite3")) == before


@pytest.mark.parametrize("failure", ["old_revision", "no_search", "bad_postflight", "bad_output"])
def test_inherited_or_incomplete_pilot_cannot_pass(prepared, monkeypatch, failure):
    root, _, _, disposition, _ = prepared
    def incomplete(*args, **kwargs):
        result = successful_cycle(*args, **kwargs)
        if failure == "old_revision": result["source_revision"] = "a" * 40
        elif failure == "no_search": result["discovery"]["searches"] = []
        elif failure == "bad_postflight": result["worker"]["post_health"] = False
        else: (root / "results" / (result["worker"]["key"] + ".json")).unlink()
        return result
    monkeypatch.setattr(standing, "_cycle_locked", incomplete)
    assert c.commission(root, disposition)["status"] == "failed_paused"
    assert runner.status(root)["paused"]


def test_metadata_guard_rejects_numerical_and_repeated_claims(prepared):
    root, _, _, _, key = prepared
    atomic(root / c.RECEIPT, {"status": "claimed", "attempts_before": 0})
    token = c._ACTIVE.set(str(root))
    try:
        with closing(ledger.connect(root)) as db:
            spec = json.loads(db.execute("SELECT spec FROM jobs WHERE key=?", (key,)).fetchone()[0])
            spec["action"] = "rna"
            with db: db.execute("UPDATE jobs SET spec=? WHERE key=?", (json.dumps(spec), key))
            with pytest.raises(ValueError, match="metadata assignment only"):
                c.metadata_claim_only(root, db)
            with db: db.execute("INSERT INTO attempts(job_key,started,ended) VALUES(?,1,2)", (key,))
            with pytest.raises(ValueError, match="one worker attempt"):
                c.metadata_claim_only(root, db)
    finally:
        c._ACTIVE.reset(token)


def test_claim_refuses_queue_change_after_prospective_selection(prepared):
    root, _, _, _, key = prepared
    atomic(root / c.RECEIPT, {"status": "claimed", "attempts_before": 0})
    token = c._ACTIVE.set(str(root))
    try:
        with closing(ledger.connect(root)) as db:
            ledger.setting(db, "paused", "0")
            selected = c.metadata_claim_only(root, db)
            assert selected == key
            assert read(root / c.RECEIPT)["selected_job"]["spec_sha256"] == key
            ledger.add(db, {"stream": "PCR-002", "protocol": "source-qualification-v1:fixture",
                            "action": "source_qualification_v1", "priority": -1})
            with pytest.raises(ValueError, match="selected job changed"):
                ledger.claim(db, expected_key=selected)
            assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == 0
    finally:
        c._ACTIVE.reset(token)


def test_abrupt_process_exit_keeps_effective_hold(prepared, monkeypatch):
    root, _, predecessor, disposition, _ = prepared
    authorization = root.parent / "synthetic-disposition.json"
    atomic(authorization, disposition)
    script = """
import os,sys
from pathlib import Path
from pdac import commissioning as c,runner,standing
from pdac.common import read
root=Path(sys.argv[1]); predecessor=Path(sys.argv[2])
runner.verify_snapshot=lambda p,**kw:read(p/'config.json')
standing.check_predecessor=lambda p:predecessor
standing.schedule_path=lambda label:root.parent/'schedules'/(label+'.plist')
standing.launch_state=lambda *args:'absent'
standing._cycle_locked=lambda *args,**kw:os._exit(91)
c.commission(root,read(sys.argv[3]))
"""
    result = subprocess.run([sys.executable, "-B", "-c", script, str(root), str(predecessor), str(authorization)],
                            env=dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1])), timeout=10)
    assert result.returncode == 91
    assert c.settings(root)["paused"] == "0"  # The process had no finally block.
    assert read(root / c.RECEIPT)["status"] == "claimed"
    assert runner.status(root)["paused"]  # The durable marker is an admission hold.
    assert standing.cycle(root)["status"] == "paused"
    assert runner.dispatch(root)["status"] == "paused"
    with pytest.raises(ValueError, match="commissioning hold"):
        runner.resume(root)
    with pytest.raises(ValueError, match="already consumed"):
        c.commission(root, disposition)


def activated_fixture(prepared, monkeypatch):
    root, old, predecessor, disposition, _ = prepared
    monkeypatch.setattr(standing, "_cycle_locked", successful_cycle)
    c.commission(root, disposition)
    runner.resume(root)  # Synthetic separately authorised activation stage.
    path = standing.schedule_path(standing.LABEL)
    path.write_bytes(plistlib.dumps({"Label": standing.LABEL,
                     "ProgramArguments": [str(root / "control"), "scheduled-cycle"]}))
    return root, old, predecessor, path


def test_stop_preserves_holds_and_removes_only_owned_schedule(prepared, monkeypatch):
    root, old, predecessor, path = activated_fixture(prepared, monkeypatch)
    prior = (c.settings(old), c.settings(predecessor))
    runner.pause(root, "postflight_health")
    state = {"live": "owned", "calls": 0}
    monkeypatch.setattr(standing, "launch_state", lambda *_: state["live"])
    def bootout(command, **kwargs):
        assert command[:2] == ["launchctl", "bootout"]
        state.update(live="absent", calls=state["calls"] + 1)
    monkeypatch.setattr(c.subprocess, "run", bootout)
    assert c.stop(root)["quiescent"]
    assert state["calls"] == 1 and not path.exists()
    assert c.settings(root)["pause_reason"] == "postflight_health"
    assert (c.settings(old), c.settings(predecessor)) == prior
    with pytest.raises(ValueError, match="commissioning hold"):
        runner.resume(root)


@pytest.mark.parametrize("problem", ["unknown", "foreign", "bootout_failure", "busy", "unfinished", "ancestor_changed"])
def test_stop_fails_closed_without_claiming_quiescence(prepared, monkeypatch, problem):
    root, old, predecessor, path = activated_fixture(prepared, monkeypatch)
    if problem == "ancestor_changed":
        runner.pause(old, "a_different_retained_hold")
    prior = (c.settings(old), c.settings(predecessor))
    state = {"live": problem if problem in ("unknown", "foreign") else "owned"}
    monkeypatch.setattr(standing, "launch_state", lambda *_: state["live"])
    def bootout(*args, **kwargs):
        if problem == "bootout_failure": raise OSError("synthetic stop failure")
        state["live"] = "absent"
    monkeypatch.setattr(c.subprocess, "run", bootout)
    if problem == "unfinished":
        with closing(ledger.connect(root)) as db, db:
            db.execute("UPDATE attempts SET ended=NULL")
    if problem == "busy":
        with runner.exclusive(root / "cycle.lock"):
            with pytest.raises(ValueError, match="still stopping"):
                c.stop(root)
    else:
        with pytest.raises((ValueError, OSError)):
            c.stop(root)
    assert c.settings(root)["paused"] == "1"
    assert c.settings(root)["pause_reason"] == "commissioning_activation_failed"
    receipt = read(root / c.RECEIPT)
    assert receipt["status"] == "failed_paused" and not receipt["stop_attempts"][-1]["quiescent"]
    assert (c.settings(old), c.settings(predecessor)) == prior
    assert path.exists() == (problem in ("unknown", "foreign", "bootout_failure", "ancestor_changed"))
