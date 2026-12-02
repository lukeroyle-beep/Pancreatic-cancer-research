"""Only disposable sleeping processes; no worker, source or scientific job."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import psutil
import pytest

from pdac import runner


def live(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


@pytest.mark.parametrize("leader_exits_first", [False, True])
def test_terminate_reaps_group_when_descendant_ignores_term(tmp_path, leader_exits_first):
    ready = tmp_path / "descendant.pid"
    descendant = (
        "import os,signal,time; from pathlib import Path; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        f"Path({str(ready)!r}).write_text(str(os.getpid())); time.sleep(60)"
    )
    leader = (
        "import subprocess,sys,time; from pathlib import Path\n"
        f"subprocess.Popen([sys.executable,'-B','-c',{descendant!r}])\n"
        f"while not Path({str(ready)!r}).exists(): time.sleep(0.01)\n"
        + ("sys.exit(0)\n" if leader_exits_first else "time.sleep(60)\n")
    )
    child = subprocess.Popen([sys.executable, "-B", "-c", leader],
                             start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    pid = None
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), "isolated descendant did not become ready"
        pid = int(ready.read_text())
        assert live(pid)
        if leader_exits_first:
            assert child.wait(timeout=5) == 0
        runner.terminate(child)
        deadline = time.monotonic() + 2
        while live(pid) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert child.poll() is not None
        assert not live(pid), "descendant survived process-group cleanup"
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=5)
        if pid is not None:
            deadline = time.monotonic() + 2
            while live(pid) and time.monotonic() < deadline:
                time.sleep(0.01)
            assert not live(pid), "fixture cleanup left a descendant"


def test_terminate_accepts_already_finished_empty_group():
    child = subprocess.Popen([sys.executable, "-B", "-c", "pass"], start_new_session=True)
    assert child.wait(timeout=5) == 0
    runner.terminate(child)


def test_terminate_never_masks_permission_error(monkeypatch):
    class Child:
        pid = 123
        def poll(self): return None
    def denied(*args):
        raise PermissionError("fixture denial")
    monkeypatch.setattr(os, "killpg", denied)
    with pytest.raises(PermissionError):
        runner.terminate(Child())
