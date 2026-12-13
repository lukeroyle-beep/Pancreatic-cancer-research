"""Isolated restart-safety fixtures: no real runtime, model or scientific jobs."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from pdac import ledger, runner, standing, restart_safety as safety
from pdac.common import atomic


def identity(path):
    value = path.stat()
    return {"device": value.st_dev, "inode": value.st_ino, "uid": value.st_uid}


def forbidden(*_args, **_kwargs):
    pytest.fail("real HOLD reached a lock, ledger, source, health or job operation")


@pytest.mark.parametrize("mode", ["real", "unknown", None])
@pytest.mark.parametrize("entry", ["dispatch", "cycle", "internal_cycle"])
def test_real_and_unknown_admission_hold_before_any_work(tmp_path, monkeypatch, mode, entry):
    atomic(tmp_path / "config.json", {"mode": mode, "restart_release": True, "hold_until": "2000-01-01"})
    monkeypatch.setattr(runner, "exclusive", forbidden)
    monkeypatch.setattr(runner, "verify_snapshot", forbidden)
    monkeypatch.setattr(ledger, "connect", forbidden)
    monkeypatch.setattr(runner, "run_claim", forbidden)
    monkeypatch.setattr(standing, "recover_cycles", forbidden)
    monkeypatch.setattr(standing.discovery, "discover", forbidden)
    monkeypatch.setattr(standing.review, "run_pending", forbidden)
    if entry == "dispatch": result = runner.dispatch(tmp_path)
    elif entry == "cycle": result = standing.cycle(tmp_path, trigger="launchd", force_discovery=True)
    else: result = standing._cycle_locked(tmp_path, 123)
    assert result == {"status": "paused", "reason": safety.HOLD_REASON}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.json"]


def test_fixture_mode_cannot_authorise_discovery_or_review(tmp_path, monkeypatch):
    atomic(tmp_path / "config.json", {"mode": "fixture"})
    monkeypatch.setattr(runner, "exclusive", forbidden)
    monkeypatch.setattr(runner, "verify_snapshot", forbidden)
    monkeypatch.setattr(standing.discovery, "discover", forbidden)
    monkeypatch.setattr(standing.review, "run_pending", forbidden)
    assert standing.cycle(tmp_path, trigger="launchd", force_discovery=True) == safety.held()
    assert standing._cycle_locked(tmp_path, 123) == safety.held()


@pytest.mark.parametrize("payload", [None, "invalid-json", "[]"])
def test_missing_or_malformed_config_holds(tmp_path, payload):
    if payload is not None: (tmp_path / "config.json").write_text(payload)
    assert safety.admission_hold(tmp_path)["reason"] == safety.HOLD_REASON


@pytest.mark.parametrize("entry", ["dispatch", "cycle", "internal_cycle"])
def test_verified_config_swap_to_real_holds_before_work(tmp_path, monkeypatch, entry):
    # Separately exercise the inner verification beneath the whole-cycle ban.
    monkeypatch.setattr(safety, "cycle_hold", lambda: None)
    atomic(tmp_path / "config.json", {"mode": "fixture"})
    def swapped(*_args, **_kwargs):
        atomic(tmp_path / "config.json", {"mode": "real"})
        return {"mode": "real"}
    monkeypatch.setattr(runner, "verify_snapshot", swapped)
    monkeypatch.setattr(ledger, "connect", forbidden)
    monkeypatch.setattr(runner, "run_claim", forbidden)
    monkeypatch.setattr(standing, "recover_cycles", forbidden)
    monkeypatch.setattr(standing.discovery, "discover", forbidden)
    monkeypatch.setattr(standing.review, "run_pending", forbidden)
    if entry == "dispatch": result = runner.dispatch(tmp_path)
    elif entry == "cycle": result = standing.cycle(tmp_path, trigger="launchd")
    else: result = standing._cycle_locked(tmp_path, 123)
    assert result == {"status": "paused", "reason": safety.HOLD_REASON}
    assert not (tmp_path / "jobs.sqlite3").exists()


@pytest.mark.parametrize("durable_reason", ["", "operator_pause", "postflight_health", "process_group_cleanup_failed"])
def test_status_exposes_hold_and_preserves_durable_pause(tmp_path, durable_reason):
    atomic(tmp_path / "config.json", {"mode": "real"})
    db = ledger.connect(tmp_path)
    ledger.setting(db, "paused", "1" if durable_reason else "0")
    ledger.setting(db, "pause_reason", durable_reason)
    ledger.setting(db, "released", "1")
    before = dict(db.execute("SELECT key,value FROM settings"))
    db.close()
    result = runner.status(tmp_path)
    assert result["paused"] is True and result["restart_safety_hold"] == safety.HOLD_REASON
    assert result["ledger_paused"] == bool(durable_reason)
    assert result["durable_pause_reason"] == durable_reason
    assert result["pause_reason"] == (durable_reason or safety.HOLD_REASON)
    db = ledger.connect(tmp_path)
    assert dict(db.execute("SELECT key,value FROM settings")) == before
    db.close()


@pytest.mark.parametrize("fault", ["missing_directory", "missing_file", "symlink", "directory", "unreadable", "wrong_inode", "wrong_device", "wrong_uid", "missing_pin", "hardlink"])
def test_peer_lock_rejects_unverified_identity_without_creation(tmp_path, fault):
    peer = tmp_path / "maths"; peer.mkdir()
    lock = peer / "dispatcher.lock"; lock.touch()
    expected = identity(lock)
    if fault == "missing_directory": lock.unlink(); peer.rmdir()
    elif fault == "missing_file": lock.unlink()
    elif fault == "symlink":
        target = peer / "other"; lock.rename(target); lock.symlink_to(target)
    elif fault == "directory": lock.unlink(); lock.mkdir()
    elif fault == "unreadable": lock.chmod(0)
    elif fault.startswith("wrong_"):
        key = {"wrong_inode": "inode", "wrong_device": "device", "wrong_uid": "uid"}[fault]
        expected[key] += 1
    elif fault == "missing_pin": expected = None
    elif fault == "hardlink": os.link(lock, peer / "alias")
    before = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    try:
        with pytest.raises((OSError, ValueError)):
            with safety.existing_peer_lock(lock, expected): pytest.fail("unverified lock entered")
        assert sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*")) == before
    finally:
        if fault == "unreadable": lock.chmod(0o600)


def test_peer_replacement_between_open_and_flock_rejects(tmp_path, monkeypatch):
    lock = tmp_path / "dispatcher.lock"; lock.touch(); expected = identity(lock)
    original = safety.fcntl.flock
    def replaced(fd, operation):
        if operation & safety.fcntl.LOCK_NB:
            lock.rename(tmp_path / "previous.lock"); lock.touch()
        return original(fd, operation)
    monkeypatch.setattr(safety.fcntl, "flock", replaced)
    with pytest.raises(ValueError, match="identity"):
        with safety.existing_peer_lock(lock, expected): pytest.fail("replaced lock entered")


def test_maths_first_defers_fixture_claim_and_pdc_first_still_lacks_priority(tmp_path):
    lock = tmp_path / "dispatcher.lock"; lock.touch(); expected = identity(lock)
    with runner.exclusive(lock) as math_fd:
        assert math_fd is not None
        with safety.existing_peer_lock(lock, expected) as pdac_fd: assert pdac_fd is None
    with safety.existing_peer_lock(lock, expected) as pdac_fd:
        assert pdac_fd is not None
        # A protected tick occurs while PDAC still owns exclusion. No priority.
        with runner.exclusive(lock) as math_fd: assert math_fd is None
    with runner.exclusive(lock) as math_fd: assert math_fd is not None


def test_fixture_dispatch_requires_pinned_peer_when_configured(tmp_path, monkeypatch):
    root = tmp_path / "pdac"; root.mkdir(); (root / "results").mkdir()
    peer = root / "fixture-mathematics"; peer.mkdir(); lock = peer / "dispatcher.lock"; lock.touch()
    cfg = {"mode": "fixture", "mathematics_lock_identity": identity(lock)}
    atomic(root / "config.json", cfg)
    db = ledger.connect(root); ledger.setting(db, "paused", "0")
    ledger.add(db, {"stream": "PCR-001", "protocol": "synthetic-only", "priority": 0}); db.close()
    monkeypatch.setattr(runner, "verify_snapshot", lambda *_a, **_k: cfg)
    claimed = []
    monkeypatch.setattr(runner, "run_claim", lambda _r, _c, _d, fds: claimed.append(len(fds)) or {"status": "synthetic"})
    with runner.exclusive(lock): assert runner.dispatch(root) == {"status": "other_research_busy"}
    assert not claimed
    assert runner.dispatch(root) == {"status": "synthetic"} and claimed == [2]
    lock.unlink(); peer.rmdir()
    assert runner.dispatch(root) == {"status": "deferred"}
    assert claimed == [2] and not peer.exists()
    db = ledger.connect(root)
    assert ledger.setting(db, "pause_reason") == "mathematics_coordination_unverified"
    assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == 0
    db.close()


def test_leader_exit_hung_descendant_retains_lock_past_protected_tick(tmp_path):
    lock = tmp_path / "dispatcher.lock"; lock.touch(); expected = identity(lock)
    ready = tmp_path / "descendant.pid"
    source = str(Path(runner.__file__).resolve().parents[1])
    descendant = ("import os,signal,time; from pathlib import Path; "
                  "signal.signal(signal.SIGTERM,signal.SIG_IGN); "
                  f"Path({str(ready)!r}).write_text(str(os.getpid())); time.sleep(30)")
    leader = (f"import sys; sys.path.insert(0,{source!r})\n"
              "import os,subprocess,time; from pathlib import Path\n"
              "from pdac.restart_safety import existing_peer_lock\n"
              f"with existing_peer_lock(Path({str(lock)!r}),{expected!r}) as fd:\n"
              f" subprocess.Popen([sys.executable,'-B','-c',{descendant!r}],pass_fds=(fd,))\n"
              f" while not Path({str(ready)!r}).exists(): time.sleep(0.01)\n"
              " os._exit(0)\n")
    child = subprocess.Popen([sys.executable, "-B", "-c", leader], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert child.wait(timeout=5) == 0 and ready.exists()
        # Virtual protected boundary: the leader is gone; the descendant outlives it.
        with runner.exclusive(lock) as tick_fd: assert tick_fd is None
        runner.terminate(child)
        with runner.exclusive(lock) as tick_fd: assert tick_fd is not None
    finally:
        try: os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        child.wait(timeout=5)


def test_cleanup_timeout_cannot_prove_priority(monkeypatch):
    class Child:
        pid = 123456
        def poll(self): return 0
        def wait(self, **_): pytest.fail("unconfirmed group incorrectly accepted")
    ticks = iter(range(100)); signals = []
    monkeypatch.setattr(runner.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)
    monkeypatch.setattr(runner.os, "killpg", lambda _pid, sig: signals.append(sig))
    with pytest.raises(subprocess.TimeoutExpired, match="owned_process_group_cleanup"):
        runner.terminate(Child())
    assert signal.SIGTERM in signals and signal.SIGKILL in signals
