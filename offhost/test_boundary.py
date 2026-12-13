"""Synthetic boundary checks. Linux acceptance is simulated on Darwin. No installed paths, real jobs or services."""
import ast
import contextlib
import fcntl
from hashlib import sha256
import json
import os
import select
import shutil
import signal
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import psutil

ROOT = Path(__file__).resolve().parents[1]
RECEIPTS = ROOT / "research/phase2/restart-20261212"
PYTHON = [sys.executable, "-I", "-S", "-B"]
# Test seam only. Production check.py has no platform override. The child is
# limited to the same three public files on both platforms.
SIMULATE_LINUX = """import runpy, sys
sys.argv = sys.argv[1:]
sys.platform = "linux"
runpy.run_path(sys.argv[0], run_name="__main__")
"""


# Acknowledging the second read makes the interruption deterministic.
# The real checker still performs all parsing and digest comparisons.
WAITING = """import runpy, sys
from types import SimpleNamespace
sys.argv = sys.argv[1:]
sys.platform = "linux"
original = sys.stdin
class Reader:
    def read(self, size):
        if size == 3835:
            print("waiting", file=sys.stderr, flush=True)
        return original.buffer.read(size)
sys.stdin = SimpleNamespace(buffer=Reader())
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def checker(stage):
    prefix = [] if sys.platform == "linux" else ["-c", SIMULATE_LINUX]
    return [*PYTHON, *prefix, str(stage / "offhost/check.py")]


# Fail in the actual child before any attempted service transition, exec,
# lock, credential access, connection, database open or filesystem write.
TRIPWIRE = """
import sys, os, runpy
def audit(event, args):
    if (event.startswith(("subprocess.", "os.exec", "os.spawn", "os.fork",
                          "os.posix_spawn", "os.system", "socket.", "fcntl.",
                          "sqlite3.", "os.remove", "os.rename", "os.mkdir",
                          "os.chmod", "os.unlink", "os.rmdir", "os.kill"))
        or (event == "ctypes.dlopen" and args[0] is not None)
        or (event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))):
        os._exit(91)
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
"""
sys.path[:0] = [str(ROOT / "phase2"), str(ROOT / "reporting")]
from pdac import ledger, runner, standing
import test_launch_reporting
import launch_reporting as launcher
import run_site_reporting as reporter


def packet():
    return b"".join((RECEIPTS / name).read_bytes() for name in
                    ("verification.json", "runtime-inspection.json"))


def snapshot(folder):
    records = {}
    for path in folder.rglob("*"):
        info = path.lstat()
        if path.is_symlink():
            content = os.readlink(path)
        elif path.is_file():
            content = sha256(path.read_bytes()).hexdigest()
        else:
            content = None
        records[str(path.relative_to(folder))] = (info.st_ino, info.st_mode, info.st_mtime_ns, content)
    return records


def invoke(argv, home, data=b""):
    return subprocess.run(argv, cwd=home, env={"HOME": str(home), "PATH": "/nonexistent"},
                          input=data, capture_output=True, timeout=8)


class ProtectedState(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.stage = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for src in (ROOT / "offhost/check.py", RECEIPTS / "verification.json",
                    RECEIPTS / "runtime-inspection.json"):
            dest = self.stage / src.relative_to(ROOT)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dest)
        self.check = checker(self.stage)
        self.runtime = self.home / "runtime"
        self.root = self.runtime / "pdac-standing-v8"
        self.root.mkdir(parents=True)
        (self.root / "config.json").write_text('{"mode":"real","successor":"standing-v1"}')
        with contextlib.closing(ledger.connect(self.root)) as db:
            ledger.setting(db, "paused", "1")
            ledger.setting(db, "pause_reason", "operator_pause")
            ledger.setting(db, "released", "1")
            ledger.add(db, dict(stream="fixture", protocol="metadata", priority=0))
            db.execute("INSERT INTO attempts(job_key,outcome,started) VALUES('old','failed',1)")
            db.commit()
        with sqlite3.connect(self.root / "programme.sqlite3") as db:
            db.executescript("CREATE TABLE reviews(state); INSERT INTO reviews VALUES('accepted'),('failed');")
        db.close()
        for name, value in (("worker.service", "disabled unregistered"), ("evening.service", "disabled"),
                            ("review-control", "active"), ("pending.json", "pending observation"),
                            ("last-good.json", "retained observation")):
            (self.root / name).write_text(value)


class Boundary(ProtectedState):
    def cli(self, script, *args):
        return invoke([*PYTHON, "-c", TRIPWIRE, str(ROOT / script), *args], self.home)

    def test_tripwire_is_live_in_cli_child(self):
        probe = self.home / "synthetic.py"
        for action in ("import subprocess; subprocess.run(['launchctl', 'print'])",
                       "open('unexpected', 'w')", "import os; os.execv('/missing', ['fixture'])"):
            probe.write_text(action)
            self.assertEqual(self.cli(probe).returncode, 91)
        self.assertFalse((self.home / "unexpected").exists())

    def test_operator_sequence_and_rollback(self):
        before = snapshot(self.home)
        for op in ["init --mode real", "init --mode fixture", "install-launchd",
                   "resume --release-pause proposed-release", "scheduled-cycle", "discover",
                   "dispatch", "status", "pause", "stop", "review-hold --reason fixture",
                   "commission-stop", "review-status", "review-activate --authorization ignored", "review-commission --authorization ignored",
                   "review-commission-recovery --authorization ignored", "commission --disposition ignored",
                   "review-upgrade-release --authorization ignored", "submit --assignment ignored",
                   "review-import --packet-id ignored --response ignored", "model-status", "rollback",
                   "uninstall", "rollback"]:
            with self.subTest(op=op):
                result = self.cli("phase2/control.py", "--root", self.root, *op.split())
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(json.loads(result.stdout), {"status": "refused",
                    "reason": runner.restart_safety.HOLD_REASON, "live_status": "unknown"})
                self.assertEqual(before, snapshot(self.home))
        child = self.cli("phase2/worker.py", "--root", self.root, "--key", "synthetic")
        self.assertEqual(child.returncode, 2, child.stderr)
        self.assertEqual(before, snapshot(self.home))

    def test_no_redirect_to_pre_hold_worker_or_mutation_on_unverified_mode(self):
        for mode in ("real", "fixture", "unknown"):
            (self.root / "config.json").write_text(json.dumps({"mode": mode}))
            before = snapshot(self.home)
            for op in ("scheduled-cycle", "rollback", "resume", "discover", "status",
                       "review-status", "pause", "stop", "submit --assignment fake"):
                result = self.cli("phase2/control.py", "--root", self.root, *op.split())
                self.assertEqual(json.loads(result.stdout)["status"], "refused")
            self.assertEqual(self.cli("phase2/worker.py", "--root", self.root,
                                      "--key", "synthetic").returncode, 2)
            self.assertEqual(standing.rollback(self.root), runner.restart_safety.held())
            self.assertEqual(before, snapshot(self.home))
        with patch.object(runner, "verify_snapshot", return_value={"mode": "real"}), \
                patch.object(ledger, "connect", side_effect=AssertionError), \
                patch.object(runner, "exclusive", side_effect=AssertionError):
            for op in ("rollback", "review-activate", "review-import", "resume", "submit"):
                response = standing.command(self.root, SimpleNamespace(command=op))
                self.assertEqual(response["status"], "paused")

    def test_disabled_wrapper_and_repeated_restore_do_not_bootstrap(self):
        fixture = test_launch_reporting.HookTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        fixture.install()  # Historical library functions with a fake service only.
        fixture.run.arguments = None
        fixture.run.calls.clear()
        before = snapshot(fixture.base)
        args = ["--manifest", fixture.manifest, "--manifest-sha256", fixture.manifest_sha]
        for op in ("install", "launch", "watch", "restore", "restore"):
            cmd = [op, *args]
            if op == "watch":
                cmd += ["--completion-fd", "0"]
            if op == "install":
                cmd = [op, "--root", fixture.root, "--installation-dir", fixture.folder,
                       "--state-dir", fixture.state, "--source-revision", "a" * 40]
            res = self.cli("reporting/launch_reporting.py", *cmd)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(json.loads(res.stdout)["reason"], "mac_reporting_held")
        for trigger in ("scheduled-cycle", "controlled-reporting-only"):
            res = self.cli("reporting/run_site_reporting.py", "--root", fixture.root, "--state-dir",
                           fixture.state, "--source-revision", "a" * 40, "--trigger", trigger)
            self.assertEqual(json.loads(res.stdout)["reason"], "mac_reporting_held")
        for trigger in ("scheduled-cycle", "controlled-reporting-only", "unknown"):
            with self.assertRaisesRegex(ValueError, "held"):
                reporter.run(fixture.root, fixture.state, "a" * 40, trigger)
        for script, argv in (
            ("export_worker_status", ["--runtime", fixture.root, "--output", fixture.state / "export",
                                      "--source-revision", "a" * 40]),
            ("upload_worker_status", [fixture.state / "pending.json"]),
            ("site_credentials", ["provision", "--stdin"]),
        ):
            res = self.cli("reporting/" + script + ".py", *argv)
            self.assertEqual(res.returncode, 2, res.stderr)
            self.assertEqual(json.loads(res.stdout)["reason"], "mac_reporting_held")
        # Connect the same disabled fake directly to the historical restore
        # helper too. Missing registration must never fall through to bootstrap.
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "registration unavailable"):
                launcher.restore(fixture.manifest, fixture.manifest_sha,
                                 plist_path=fixture.plist, run=fixture.run)
        self.assertIsNone(fixture.run.arguments)
        self.assertEqual([c[0] for c in fixture.run.calls], ["print", "print"])
        # A disabled override and a loaded job are independent states.
        fixture.run.arguments = launcher.wrapped_arguments(fixture.m, fixture.manifest, fixture.manifest_sha)
        for disabled in (True, None):
            fixture.run.disabled = disabled
            with self.assertRaisesRegex(ValueError, "disabled"):
                launcher.restore(fixture.manifest, fixture.manifest_sha,
                                 plist_path=fixture.plist, run=fixture.run)
        # Even direct library calls have no implicit service or process backend.
        for fn, args in ((launcher.restore, (fixture.manifest, fixture.manifest_sha)),
                         (launcher.install, (fixture.root, fixture.folder, fixture.state, "a" * 40)),
                         (launcher.launch, (fixture.manifest, fixture.manifest_sha)),
                         (launcher.watch, (fixture.manifest, fixture.manifest_sha, 0))):
            with self.assertRaises(TypeError):
                fn(*args)
        self.assertEqual([c[0] for c in fixture.run.calls], ["print", "print"])
        self.assertEqual(snapshot(fixture.base), before)

    def test_offhost_exact_input_only_and_replay(self):
        before = snapshot(self.home)
        data = b"".join((self.stage / RECEIPTS.relative_to(ROOT) / name).read_bytes()
                        for name in ("verification.json", "runtime-inspection.json"))
        self.assertEqual(data, packet())
        passed = invoke(self.check + ["check"], self.stage, data)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(invoke(self.check + ["check"], self.stage, data).stdout, passed.stdout)
        result = json.loads(passed.stdout)
        self.assertFalse(result["mac_admitted"] or result["research_admitted"])
        self.assertEqual(result["report_revision_mismatches"], 5)
        self.assertEqual(result["matched_reporting_hashes"], 2)
        self.assertEqual(result["status"], "historical_receipts_checked")
        self.assertEqual(result["live_status"], "unknown")
        self.assertEqual(result["historical_worker"], "disabled_unregistered")
        self.assertEqual(result["historical_pause"], "operator_pause")
        self.assertEqual(result["evening_review"], "reported_disabled_unverified")
        for cmd, raw in [(self.check + ["check"], d) for d in
                         (data[:-1], data[3678:] + data[:3678], b"", data + b"extra", data.replace(b"operator_pause", b"operator_start"),
                          data.replace(b'"production_changes": 0', b'"production_changes": 1'))] + [
                             (self.check + ["dispatch"], data), (self.check + ["rollback"], data),
                             (self.check + ["check", "--root", str(self.root)], data),
                             ([sys.executable, "-B", self.check[-1], "check"], data)]:
            out = invoke(cmd, self.stage, raw)
            self.assertEqual(out.returncode, 2)
            self.assertEqual(json.loads(out.stdout)["status"], "refused")
        self.assertEqual(snapshot(self.home), before)

    def test_audit_has_no_secondary_effects(self):
        # Instrument the exact entry after loading the standard library.
        # Any additional open, network, process or lock event fails the test.
        code = """
import sys, hashlib, json
sys.argv = sys.argv[1:]
sys.platform = "linux"
with open(sys.argv[0], "rb") as source:
    code = compile(source.read(), sys.argv[0], "exec")
def audit(event, args):
    if event.startswith(("open", "socket.", "os.", "subprocess.", "fcntl.", "sqlite3.", "time.sleep")):
        sys.exit(91)
sys.addaudithook(audit)
exec(code, {"__name__": "__main__"})
"""
        for data, expected in ((packet(), 0), (b"malformed", 2)):
            result = invoke(PYTHON + ["-c", code, self.check[-1], "check"], self.stage, data)
            self.assertEqual(result.returncode, expected, result.stderr)

    def test_platform_refusal_precedes_input(self):
        prefix = [] if sys.platform == "darwin" else ["-c", SIMULATE_LINUX.replace("linux", "darwin")]
        # Do not send data or EOF. A read here would hang instead of refusing.
        with subprocess.Popen([*PYTHON, *prefix, self.check[-1], "check"], cwd=self.stage,
                              env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                self.assertEqual(proc.wait(timeout=5), 2)
                self.assertEqual(json.loads(proc.stdout.read())["status"], "refused")
            finally:
                if proc.poll() is None:
                    proc.kill()

    def test_missing_or_replaced_paths_cannot_become_admission(self):
        peer = self.home / "Research/runs/a398769"
        lock = peer / "dispatcher.lock"
        with patch.object(Path, "home", return_value=self.home), \
                patch.object(runner, "exclusive", side_effect=AssertionError), \
                patch.object(ledger, "connect", side_effect=AssertionError):
            for kind in ("absent", "empty", "present", "replaced", "link"):
                if kind == "empty":
                    peer.mkdir(parents=True)
                if kind == "present":
                    lock.touch()
                if kind == "replaced":
                    lock.rename(peer / "old")
                    lock.touch()
                if kind == "link":
                    lock.unlink()
                    lock.symlink_to(peer / "old")
                before = snapshot(self.home)
                self.assertEqual(runner.dispatch(self.root)["status"], "paused")
                self.assertEqual(standing.cycle(self.root, trigger="launchd")["status"], "paused")
                self.assertEqual(snapshot(self.home), before)
                self.assertFalse(kind == "absent" and peer.exists())


# Only these functions from Mathematics cad333f1 are used. Never import or
# launch a dispatcher. Supply *copies* of two public source files, never a root.
def extract(name, digest, functions, scope):
    data = (Path(os.environ["MATHS_SOURCE"]) / name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("review the new Mathematics identity first")
    nodes = [n for n in ast.parse(data).body if isinstance(n, ast.FunctionDef) and n.name in functions]
    if {n.name for n in nodes} != set(functions):
        raise ValueError("missing source")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), name, "exec"), scope)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def process(pid):
    # Exact argv, status and cwd, only from children created by these tests.
    proc = psutil.Process(pid)
    return SimpleNamespace(pid=pid, info=proc.as_dict(attrs=["cmdline", "status"]),
                           cwd=proc.cwd)


@unittest.skipUnless(os.environ.get("MATHS_SOURCE"), "pinned Mathematics copies required")
class Ordering(ProtectedState):
    def setUp(self):
        super().setUp()
        self.maths = self.home / "maths"
        self.maths.mkdir()
        (self.maths / "dispatcher.lock").touch()
        legacy = self.runtime / "pdac-standing-v2"
        legacy.mkdir()
        for name in ("dispatcher.lock", "cycle.lock", "worker.lock"):
            (legacy / name).touch()
        self.owned = []
        view = SimpleNamespace(STATUS_ZOMBIE=psutil.STATUS_ZOMBIE,
                               AccessDenied=psutil.AccessDenied, NoSuchProcess=psutil.NoSuchProcess,
                               process_iter=lambda _: [process(pid) for pid in self.owned])
        def nonblocking(fd, flags):
            if flags != fcntl.LOCK_UN:
                self.assertTrue(flags & fcntl.LOCK_NB, "blocking lock in dispatch path")
            return fcntl.flock(fd, flags)

        locks = SimpleNamespace(flock=nonblocking, LOCK_EX=fcntl.LOCK_EX,
                                LOCK_NB=fcntl.LOCK_NB, LOCK_UN=fcntl.LOCK_UN)
        scope = dict(os=os, Path=Path, contextlib=contextlib, fcntl=locks,
                     require=require, psutil=view, PDAC=self.runtime)
        extract("runner.py", "218ae95195ccc7d28bd894d37847fcec523d335076a2cc79299afa1687f3302f",
                ["dispatcher_lock"], scope)
        extract("exclusive.py", "fd2e2567afa4887a5bb003eeafaceeb303590285b4086971d0953b132939af92",
                ["peer_guard", "peer_processes"], scope)
        self.dispatcher = scope["dispatcher_lock"]
        self.peer = scope["peer_guard"]

    def tick(self, on_admit=None):
        with self.dispatcher(self.maths) as fd:
            if fd is None:
                return "already_active"
            with self.peer() as peers:
                if not peers:
                    return "peer_busy"
                if on_admit:
                    on_admit()
                return "admit"

    @contextlib.contextmanager
    def checking(self, interrupt=False):
        # Keep the input incomplete across the protected event. The child
        # cannot finish until the test supplies EOF or interrupts it.
        argv = [*PYTHON, "-c", WAITING, self.check[-1], "check"]
        with subprocess.Popen(argv, cwd=self.stage, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}) as proc:
            self.owned.append(proc.pid)
            try:
                proc.stdin.write(packet()[:3678])
                proc.stdin.flush()
                self.assertTrue(select.select([proc.stderr], [], [], 5)[0])
                self.assertEqual(proc.stderr.readline(), b"waiting\n")
                self.assertIsNone(proc.poll())
                yield proc
                self.assertIsNone(proc.poll())
                if interrupt:
                    proc.send_signal(signal.SIGINT)
                    # Hold stdin open until exit. EOF must not be the reason
                    # the checker returned from the interrupted second read.
                    self.assertNotEqual(proc.wait(timeout=5), 0)
                    self.assertEqual(proc.stdout.read(), b"")
                else:
                    stdout, err = proc.communicate(packet()[3678:], timeout=5)
                    self.assertEqual(proc.returncode, 0, err)
                    self.assertFalse(json.loads(stdout)["mac_admitted"])
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)
                self.owned.remove(proc.pid)

    @contextlib.contextmanager
    def suspended(self):
        # Suspend only this disposable checker across a coalesced wake.
        with self.checking() as proc:
            proc.send_signal(signal.SIGSTOP)
            try:
                deadline = time.monotonic() + 5
                while psutil.Process(proc.pid).status() != psutil.STATUS_STOPPED:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.01)
                yield
            finally:
                proc.send_signal(signal.SIGCONT)

    def replay(self, order, local_busy_until=0):
        # Selected virtual times in seconds since midnight. Sleep starts at
        # 08:44 and coalesces the 08:45, 09:00 and 09:15 timers into one wake.
        # The restart races an active dispatcher, then wakes again after exit.
        trace = []
        protected = snapshot(self.home)
        due_times = (27900, 28800, 29700, 30600, 30618, 31500, 64800, 71100, 72000, 72900)
        for due in due_times:
            wake = {30600: 30617, 31500: 33421}.get(due, due)
            active = []
            start = None

            def admitted():
                nonlocal start
                start = max(wake, local_busy_until)
                if due == 30600:
                    active.append(self.tick())  # second wake while lock held
                if order == "maths-first":
                    with self.checking():
                        self.assertEqual(snapshot(self.home), protected)

            # At simultaneous delivery exercise both serializations of the
            # guard. Deliberate local resource occupancy can shift start even
            # on a successful first attempt. No wall-clock latency is inferred.
            if order == "completed":
                with self.checking():
                    pass
            overlap = self.suspended if due == 31500 else self.checking
            with overlap() if order == "overlap" else contextlib.nullcontext():
                status = self.tick(admitted)
            trace.append((due, wake, start, status, active))
        return trace

    @staticmethod
    def difference(baseline, trace):
        deferred = delay = 0
        for prior, current in zip(baseline, trace, strict=True):
            if current[:2] != prior[:2] or current[4] != prior[4]:
                raise AssertionError("wake or duplicate handling changed")
            if current[3] != prior[3]:
                deferred += 1
            elif current[2] is not None:
                delay += max(0, current[2] - prior[2])
        return deferred, delay

    def test_wake_trace_vs_no_worker_and_rollback(self):
        before = snapshot(self.home)
        baseline = self.replay("absent")
        self.assertEqual([s for _, _, _, s, _ in baseline], ["admit"] * 10)
        self.assertEqual([v for *_, v in baseline if v], [["already_active"]])
        self.assertEqual([start - due for due, _, start, _, _ in baseline],
                         [0, 0, 0, 17, 0, 1921, 0, 0, 0, 0])
        for order in ("maths-first", "overlap", "completed"):
            trace = self.replay(order)
            self.assertEqual(self.difference(baseline, trace), (0, 0))
            self.assertEqual(trace, baseline)
            self.assertEqual(snapshot(self.home), before)
        for _ in range(2):
            with self.checking(interrupt=True):
                self.assertEqual(self.tick(), "admit")
            self.assertEqual(snapshot(self.home), before)
            self.assertEqual(self.replay("absent"), baseline)
            self.assertEqual(snapshot(self.home), before)
        shutil.rmtree(self.stage)  # this test's separate disposable staging area
        self.assertEqual(self.replay("absent"), baseline)
        self.assertEqual(snapshot(self.home), before)

    def test_comparison_detects_deferral_and_delay_independently(self):
        baseline = self.replay("absent")
        delayed = self.replay("absent", local_busy_until=27907)
        self.assertEqual(self.difference(baseline, delayed), (0, 7))
        with runner.exclusive(self.maths / "dispatcher.lock"):
            denied = self.replay("absent")
        self.assertEqual(denied[0][3], "already_active")
        self.assertEqual(self.difference(baseline[:1], denied[:1]), (1, 0))

    def test_lock_faults_match_baseline_including_existing_holds(self):
        lock = self.runtime / "pdac-standing-v2/cycle.lock"
        lock.rename(lock.with_suffix(".saved"))
        before = snapshot(self.home)
        for scope in (contextlib.nullcontext(), self.checking()):
            with scope, self.assertRaisesRegex(ValueError, "ownership lock missing"):
                self.tick()
            self.assertEqual(snapshot(self.home), before)
        lock.touch()
        before = snapshot(self.home)
        self.assertEqual(self.tick(), "admit")
        with self.checking():
            self.assertEqual(self.tick(), "admit")
        self.assertEqual(snapshot(self.home), before)

    def test_negative_controls_detect_a_local_reporter_and_surviving_child(self):
        # An old local lock or even an idle process with a matching path is
        # sufficient to interfere. These are counterexamples, not allowed jobs.
        with runner.exclusive(self.maths / "dispatcher.lock"):
            self.assertEqual(self.tick(), "already_active")
        with runner.exclusive(self.runtime / "pdac-standing-v2/cycle.lock"):
            self.assertEqual(self.tick(), "peer_busy")
        with subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", "input()",
                               str(self.runtime / "reporter")], stdin=subprocess.PIPE,
                              start_new_session=True, cwd=self.home) as reporter_process:
            self.owned.append(reporter_process.pid)
            try:
                self.assertEqual(self.tick(), "peer_busy")
            finally:
                reporter_process.communicate(b"done\n", timeout=5)
                self.owned.clear()
        # Leader exits, detached descendant retains only the runtime cwd.
        # Pipe EOF is the bounded cleanup signal. No real reporter is used.
        source = """import os, sys, select
if os.fork():
    os._exit(0)
os.setsid()
print(os.getpid(), flush=True)
select.select([sys.stdin], [], [], 10)
print("closed", flush=True)
"""
        with subprocess.Popen([sys.executable, "-I", "-B", "-S", "-c", source], cwd=self.runtime,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as leader:
            self.assertEqual(leader.wait(timeout=5), 0)
            survivor = psutil.Process(int(leader.stdout.readline()))
            self.owned.append(survivor.pid)
            try:
                self.assertEqual(self.tick(), "peer_busy")
            finally:
                leader.stdin.close()
                self.assertEqual(leader.stdout.read(), b"closed\n")
                survivor.wait(timeout=5)
                self.assertFalse(survivor.is_running())
                self.owned.remove(survivor.pid)
        self.assertEqual(self.tick(), "admit")


if __name__ == "__main__":
    unittest.main()
