import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import plistlib
import psutil

import pytest

from pdac import health, ledger, runner
from pdac.common import digest, key_for, read

SOURCE = Path(__file__).resolve().parents[1]


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    root = tmp_path / "pdac"
    runner.initialize(root, SOURCE, "fixture")
    monkeypatch.setattr(health, "probe", lambda *a, **k: {"healthy": True, "reasons": [], "fixture_probe": True})
    monkeypatch.setattr(health, "resources", lambda *a, **k: {
        "pressure": 1, "available_percent": 50, "free_bytes": 40_000_000_000,
        "rss_bytes": 10_000_000, "runtime_bytes": 1_000_000})
    runner.resume(root)
    return root


def square_job(root, negative=False, count=8, delay=0):
    db = ledger.connect(root)
    spec = {"stream": "PCR-001", "protocol": "fixture-squares-v1", "action": "fixture_squares",
            "priority": -10, "count": count, "delay": delay, "negative_control": negative,
            "input_sha256": key_for({"n": count})}
    key = ledger.add(db, spec)
    db.close()
    return key


def job(root, key):
    return next(j for j in runner.status(root)["jobs"] if j["key"] == key)


def test_success_noop_and_blocked_stream_progress(runtime):
    first = runner.dispatch(runtime)
    assert first["status"] == "verified"
    result = runtime / "results" / (first["key"] + ".json")
    before = (digest(result), result.stat().st_mtime_ns)
    assert read(result)["analysis"]["difference_pp_locked_minus_random"] == 20
    assert runner.dispatch(runtime) == {"status": "idle"}
    assert (digest(result), result.stat().st_mtime_ns) == before
    state = runner.status(runtime)
    assert len([j for j in state["jobs"] if j["state"] == "blocked"]) == 4
    assert state["unattended_model_calls"] == 0


def test_deliberate_failed_control_retained_and_other_stream_continues(runtime):
    key = square_job(runtime, negative=True)
    assert runner.dispatch(runtime)["status"] == "blocked"
    assert job(runtime, key)["attempts"] == 1
    assert not (runtime / "results" / (key + ".json")).exists()
    assert read(runtime / "failure.json")["class"] == "ValueError"
    assert runner.dispatch(runtime)["status"] == "verified"


def test_overlap_lock_prevents_claim(runtime):
    with runner.exclusive(runtime / "dispatcher.lock") as fd:
        assert fd is not None
        assert runner.dispatch(runtime) == {"status": "busy"}
    assert all(j["attempts"] == 0 for j in runner.status(runtime)["jobs"])


def test_atomic_claim_across_connections(runtime):
    first, second = ledger.connect(runtime), ledger.connect(runtime)
    assert ledger.claim(first) is not None
    assert ledger.claim(second) is None
    first.close()
    second.close()


def test_interruption_checkpoint_and_recovery(runtime):
    key = square_job(runtime, count=100, delay=0.03)
    checkpoint = runtime / "checkpoints" / (key + ".json")
    def interrupt_after_checkpoint():
        deadline = time.monotonic() + 30
        while not checkpoint.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        os.kill(os.getpid(), signal.SIGTERM)
    thread = threading.Thread(target=interrupt_after_checkpoint)
    thread.start()
    result = runner.dispatch(runtime)
    thread.join()
    assert result["status"] == "queued"
    state = read(checkpoint)
    assert 1 < state["next"] < 101
    assert runner.status(runtime)["paused"]
    runner.resume(runtime)
    assert runner.dispatch(runtime)["status"] == "verified"
    assert read(runtime / "results" / (key + ".json"))["sum_of_squares"] == 338350
    assert job(runtime, key)["attempts"] == 2


def test_stale_claim_recovered_and_attempts_bounded(runtime):
    db = ledger.connect(runtime)
    row = ledger.claim(db)
    assert row
    db.close()
    assert runner.dispatch(runtime)["status"] == "verified"
    assert job(runtime, row["key"])["attempts"] == 2
    db = ledger.connect(runtime)
    with db:
        db.execute("UPDATE jobs SET state='running' WHERE key=?", (row["key"],))
    db.close()
    assert runner.dispatch(runtime)["status"] == "idle"
    assert job(runtime, row["key"])["state"] == "blocked"


def test_corrupt_checkpoint_fails_control(runtime):
    key = square_job(runtime)
    (runtime / "checkpoints" / (key + ".json")).write_text('{"next": 4, "total": 999}')
    assert runner.dispatch(runtime)["status"] == "blocked"


def test_source_drift_and_output_drift_fail_closed(runtime):
    assert runner.dispatch(runtime)["status"] == "verified"
    output = next((runtime / "results").glob("*.json"))
    output.write_text("{}")
    assert runner.dispatch(runtime)["status"] == "idle"
    assert job(runtime, output.stem)["reason"] == "durable_output_integrity"
    assert not runner.status(runtime)["pilot_verified"]
    (runtime / "snapshot/worker.py").write_text("pass\n")
    with pytest.raises(ValueError, match="source changed"):
        runner.dispatch(runtime)


def test_health_gate_never_claims(runtime, monkeypatch):
    monkeypatch.setattr(health, "probe", lambda *a: {"healthy": False, "reasons": ["memory_pressure"]})
    assert runner.dispatch(runtime)["status"] == "deferred"
    assert all(j["attempts"] == 0 for j in runner.status(runtime)["jobs"])
    assert runner.status(runtime)["paused"]


def test_real_pause_and_launchd_gates(tmp_path):
    root = tmp_path / "real"
    runner.initialize(root, SOURCE, "real")
    command = [sys.executable, "-B", str(root / "snapshot/control.py"), "--root", str(root)]
    result = subprocess.run(command + ["dispatch"], capture_output=True, text=True)
    assert result.returncode == 2
    assert json.loads(result.stdout) == {"status": "refused", "reason": runner.restart_safety.HOLD_REASON,
                                         "live_status": "unknown"}
    with pytest.raises(ValueError, match="frozen execution identity"):
        runner.resume(root)
    denied = subprocess.run(command + ["resume"], capture_output=True, text=True)
    assert denied.returncode == 2 and json.loads(denied.stdout)["reason"] == runner.restart_safety.HOLD_REASON
    denied = subprocess.run(command + ["install-launchd"], capture_output=True, text=True)
    assert denied.returncode == 2 and json.loads(denied.stdout)["reason"] == runner.restart_safety.HOLD_REASON
    assert not (root / "inputs/lockeddesign-1.0.0.csv").exists()


def test_fixture_cannot_activate_launchd(runtime):
    assert runner.dispatch(runtime)["status"] == "verified"
    with pytest.raises(ValueError, match="real pilot"):
        runner.install_launchd(runtime)


def test_health_measurement_errors_are_fail_closed(tmp_path, monkeypatch):
    def failed(*a): raise OSError("fixture")
    monkeypatch.setattr(health, "resources", failed)
    result = health.probe(tmp_path)
    assert not result["healthy"]
    assert result["reasons"] == ["health_measurement_unavailable"]
    assert result["measurement_failure"] == {"component": "resources", "exception_type": "OSError"}


def test_cleanup_failure_retains_attempt_and_durable_pause(runtime, monkeypatch):
    cleanup = runner.terminate
    def failed_cleanup(child):
        cleanup(child)  # Do not leak an actual fixture process.
        raise subprocess.TimeoutExpired("owned_process_group_cleanup", 10)
    monkeypatch.setattr(runner, "terminate", failed_cleanup)
    result = runner.dispatch(runtime)
    state = runner.status(runtime)
    assert result["status"] == "queued"
    assert state["paused"]
    assert state["pause_reason"] == "process_group_cleanup_failed"
    assert not state["pilot_verified"]
    assert job(runtime, result["key"])["attempts"] == 1
    assert job(runtime, result["key"])["reason"] == "process_group_cleanup_failed"


def test_direct_worker_refuses_paused_runtime(tmp_path):
    root = tmp_path / "real"
    runner.initialize(root, SOURCE, "real")
    result = subprocess.run([sys.executable, "-B", str(root / "snapshot/worker.py"),
                             "--root", str(root), "--key", "invalid"], capture_output=True)
    assert result.returncode != 0
    assert list((root / "inputs").iterdir()) == []
    assert list((root / "results").iterdir()) == []


def test_stale_snakemake_lock_is_not_an_execution_lock(runtime):
    locks = runtime / ".snakemake/locks"
    locks.mkdir(parents=True)
    (locks / "0.output.lock").write_text("stale fixture lock\n")
    assert runner.dispatch(runtime)["status"] == "verified"


def test_fixture_status_requires_direct_frozen_entry(runtime):
    for entry, expected in ((SOURCE / "control.py", 2), (runtime / "snapshot/control.py", 0)):
        result = subprocess.run([sys.executable, "-B", str(entry),
                                 "--root", str(runtime), "status"], capture_output=True, text=True)
        assert result.returncode == expected
        if expected:
            assert json.loads(result.stdout)["reason"] == runner.restart_safety.HOLD_REASON
        else:
            assert json.loads(result.stdout)["mode"] == "fixture"


def test_snapshot_worker_requires_running_matching_claim(runtime):
    key = square_job(runtime)
    result = subprocess.run([sys.executable, "-B", str(runtime / "snapshot/worker.py"),
                             "--root", str(runtime), "--key", key], capture_output=True)
    assert result.returncode != 0
    assert not (runtime / "results" / (key + ".json")).exists()


def test_sigkill_dispatcher_and_workflow_then_restart(runtime):
    key = square_job(runtime, count=100, delay=0.04)
    owned_group = runtime / "fixture-owned-process-group.pid"
    code = "\n".join([
        "import sys; sys.path.insert(0, " + repr(str(SOURCE)) + ")",
        "from pathlib import Path",
        "from pdac import runner, health",
        "health.probe=lambda *a,**k: {'healthy':True,'reasons':[],'fixture_probe':True}",
        "health.resources=lambda *a,**k: {'pressure':1,'available_percent':50,'free_bytes':40000000000,'rss_bytes':10000000,'runtime_bytes':1000000}",
        "original_popen = runner.subprocess.Popen",
        "def record_owned_group(*args, **kwargs):",
        "    process = original_popen(*args, **kwargs)",
        "    Path(" + repr(str(owned_group)) + ").write_text(str(process.pid))",
        "    return process",
        "runner.subprocess.Popen = record_owned_group",
        "runner.dispatch(Path(" + repr(str(runtime)) + "))",
    ])
    child = subprocess.Popen([sys.executable, "-B", "-c", code], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    group = None
    try:
        checkpoint = runtime / "checkpoints" / (key + ".json")
        deadline = time.monotonic() + 20
        while not checkpoint.exists() and time.monotonic() < deadline:
            assert child.poll() is None
            time.sleep(0.02)
        assert checkpoint.exists()
        # Record our fixture Popen identity directly; no whole-host process scan.
        group = int(owned_group.read_text())
        child.kill()
        child.wait(timeout=5)
        assert runner.dispatch(runtime) == {"status": "busy"}  # inherited flock
        os.killpg(group, signal.SIGKILL)
        time.sleep(0.2)
        result = runner.dispatch(runtime)
        assert result["status"] == "verified"
        assert job(runtime, key)["attempts"] == 2
        assert read(runtime / "results" / (key + ".json"))["sum_of_squares"] == 338350
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if group:
            try: os.killpg(group, signal.SIGKILL)
            except ProcessLookupError: pass


def test_uninstall_failure_retains_plist(runtime, monkeypatch, tmp_path):
    home = tmp_path / "fake-home"
    path = home / "Library/LaunchAgents" / (runner.LABEL + ".plist")
    path.parent.mkdir(parents=True)
    path.write_bytes(plistlib.dumps({"ProgramArguments": [str(runtime / "control"), "dispatch"]}))
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Permission denied"))
    with pytest.raises(RuntimeError, match="not verified"):
        runner.uninstall_launchd(runtime)
    assert path.exists()


def test_activation_checks_current_certificate_not_sticky_flag(runtime, monkeypatch):
    result = runner.dispatch(runtime)
    db = ledger.connect(runtime)
    ledger.setting(db, "released", "1")
    db.close()
    assert runner.status(runtime)["pilot_verified"]
    (runtime / "results" / (result["key"] + ".json")).unlink()
    monkeypatch.setattr(runner, "verify_snapshot", lambda *a, **k: {"mode": "real"})
    with pytest.raises(ValueError, match="output integrity"):
        runner.install_launchd(runtime)
