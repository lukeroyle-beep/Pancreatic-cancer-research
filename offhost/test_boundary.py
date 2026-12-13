"""Linux-only synthetic boundary checks. No installed paths, real jobs or services."""
import ast
import contextlib
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if sys.platform != "linux":
    raise unittest.SkipTest("off-host Linux tests only")

ROOT = Path(__file__).resolve().parents[1]
RECEIPTS = ROOT / "research/phase2/restart-20261212"
CHECK = [sys.executable, "-I", "-S", "-B", str(ROOT / "offhost/check.py")]
sys.path[:0] = [str(ROOT / "phase2"), str(ROOT / "reporting")]
from pdac import ledger, runner, standing
import test_launch_reporting
import launch_reporting as launcher
import run_site_reporting as reporter


def packet():
    return b"".join((RECEIPTS / name).read_bytes() for name in
                    ("verification.json", "runtime-inspection.json"))


def snapshot(folder):
    return {str(p.relative_to(folder)): (p.stat().st_ino, p.stat().st_mode,
                                         sha256(p.read_bytes()).hexdigest())
            for p in folder.rglob("*") if p.is_file()}


def invoke(argv, home, data=b""):
    return subprocess.run(argv, cwd=home, env={"HOME": str(home), "PATH": "/nonexistent"},
                          input=data, capture_output=True, timeout=8)


class Boundary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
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
        for name, value in (("operator", "disabled unregistered"), ("evening", "disabled"),
                            ("review-control", "active"), ("pending", "pending observation"),
                            ("last-good", "retained observation")):
            (self.root / name).write_text(value)

    def cli(self, script, *args):
        return invoke([sys.executable, "-B", "-S", str(ROOT / script), *args], self.home)

    def test_operator_sequence_and_rollback(self):
        before = snapshot(self.home)
        for op in ["init --mode real", "init --mode fixture", "install-launchd",
                   "resume --release-pause proposed-release", "scheduled-cycle", "discover",
                   "dispatch", "review-activate --authorization ignored", "review-commission --authorization ignored",
                   "review-commission-recovery --authorization ignored", "commission --disposition ignored",
                   "review-upgrade-release --authorization ignored", "submit --assignment ignored",
                   "review-import --packet-id ignored --response ignored", "model-status", "rollback",
                   "uninstall", "rollback"]:
            with self.subTest(op=op):
                result = self.cli("phase2/control.py", "--root", self.root, *op.split())
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(json.loads(result.stdout)["reason"], runner.restart_safety.HOLD_REASON)
                self.assertEqual(before, snapshot(self.home))
        child = self.cli("phase2/worker.py", "--root", self.root, "--key", "synthetic")
        self.assertEqual(child.returncode, 2, child.stderr)
        self.assertEqual(before, snapshot(self.home))

    def test_no_redirect_to_pre_hold_worker_or_mutation_on_unverified_mode(self):
        for mode in ("real", "fixture", "unknown"):
            (self.root / "config.json").write_text(json.dumps({"mode": mode}))
            before = snapshot(self.home)
            for op in ("scheduled-cycle", "rollback", "resume", "discover"):
                result = self.cli("phase2/control.py", "--root", self.root, op)
                self.assertEqual(json.loads(result.stdout)["status"], "paused")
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
        with self.assertRaises(ValueError):
            reporter.run(fixture.root, fixture.state, "a" * 40, "scheduled-cycle")
        # Even direct library calls have no implicit service or process backend.
        for fn, args in ((launcher.restore, (fixture.manifest, fixture.manifest_sha)),
                         (launcher.install, (fixture.root, fixture.folder, fixture.state, "a" * 40)),
                         (launcher.launch, (fixture.manifest, fixture.manifest_sha)),
                         (launcher.watch, (fixture.manifest, fixture.manifest_sha, 0))):
            with self.assertRaises(TypeError):
                fn(*args)
        self.assertIsNone(fixture.run.arguments)
        self.assertEqual(fixture.run.calls, [])
        self.assertEqual(snapshot(fixture.base), before)

    def test_offhost_exact_input_only_and_replay(self):
        before = snapshot(self.home)
        data = packet()
        passed = invoke(CHECK + ["check"], self.home, data)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(invoke(CHECK + ["check"], self.home, data).stdout, passed.stdout)
        result = json.loads(passed.stdout)
        self.assertFalse(result["mac_admitted"] or result["research_admitted"])
        self.assertEqual(result["report_revision_mismatches"], 5)
        self.assertEqual(result["matched_reporting_hashes"], 2)
        for cmd, raw in [(CHECK + ["check"], d) for d in
                         (data[:-1], b"", data + b"extra", data.replace(b"operator_pause", b"operator_start"),
                          data.replace(b'"production_changes": 0', b'"production_changes": 1'))] + [
                             (CHECK + ["dispatch"], data), (CHECK + ["rollback"], data),
                             (CHECK + ["check", "--root", str(self.root)], data),
                             ([sys.executable, "-B", CHECK[-1], "check"], data)]:
            out = invoke(cmd, self.home, raw)
            self.assertEqual(out.returncode, 2)
            self.assertEqual(json.loads(out.stdout)["status"], "refused")
        self.assertEqual(snapshot(self.home), before)

    def test_audit_has_no_secondary_effects(self):
        # Instrument the exact entry after loading the standard library.
        # Any additional open, network, process or lock event fails the test.
        code = """
import sys, runpy
sys.argv = sys.argv[1:]
main = runpy.run_path(sys.argv[0])["main"]
def audit(event, args):
    if event.startswith(("open", "socket.", "os.", "subprocess.", "fcntl.", "sqlite3.")):
        raise AssertionError(event)
sys.addaudithook(audit)
sys.exit(main())
"""
        for data, expected in ((packet(), 0), (b"malformed", 2)):
            result = invoke(CHECK[:4] + ["-c", code, CHECK[-1], "check"], self.home, data)
            self.assertEqual(result.returncode, expected, result.stderr)

    def test_platform_refusal_precedes_input(self):
        script = "import sys,runpy;sys.platform='darwin';sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')"
        result = invoke(CHECK[:4] + ["-c", script, CHECK[-1], "check"], self.home, packet())
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "refused")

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
    # Only our own fixture processes, never a machine-wide process enumeration.
    directory = Path("/proc") / str(pid)
    args = directory.joinpath("cmdline").read_bytes().strip(b"\0").decode().split("\0")
    return SimpleNamespace(pid=pid, info={"cmdline": args, "status": "sleeping"},
                           cwd=lambda: os.readlink(directory / "cwd"))


@unittest.skipUnless(os.environ.get("MATHS_SOURCE"), "pinned Mathematics copies required")
class Ordering(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.maths = self.home / "maths"
        self.maths.mkdir()
        self.runtime = self.home / "runtime"
        legacy = self.runtime / "pdac-standing-v2"
        legacy.mkdir(parents=True)
        for name in ("dispatcher.lock", "cycle.lock", "worker.lock"):
            (legacy / name).touch()
        self.owned = []
        view = SimpleNamespace(STATUS_ZOMBIE="zombie",
                               process_iter=lambda _: [process(pid) for pid in self.owned])
        scope = dict(os=os, Path=Path, contextlib=contextlib, fcntl=fcntl,
                     require=require, psutil=view, PDAC=self.runtime)
        extract("runner.py", "218ae95195ccc7d28bd894d37847fcec523d335076a2cc79299afa1687f3302f",
                ["dispatcher_lock"], scope)
        extract("exclusive.py", "fd2e2567afa4887a5bb003eeafaceeb303590285b4086971d0953b132939af92",
                ["peer_guard", "peer_processes"], scope)
        self.dispatcher = scope["dispatcher_lock"]
        self.peer = scope["peer_guard"]

    def tick(self):
        with self.dispatcher(self.maths) as fd:
            if fd is None:
                return "already_active"
            with self.peer() as peers:
                return "admit" if peers else "peer_busy"

    def test_wake_trace_vs_no_worker_and_rollback(self):
        # Times are fixed external stimuli, NOT observed execution timestamps.
        # Include both reviews, 900-second wakes, a late wake, a duplicate
        # restart and a gap across sleep. Compare first-attempt admission.
        wakes = (27900, 28800, 29700, 30617, 30617, 64800, 71100, 72000, 72900)
        baseline = [(t, self.tick()) for t in wakes]
        self.assertEqual([s for _, s in baseline], ["admit"] * len(wakes))
        before = snapshot(self.home)
        for order in ("maths-first", "overlap", "offhost-first"):
            trace = []
            for t in wakes:
                with contextlib.ExitStack() as stack:
                    if order == "maths-first":
                        self.assertIsNotNone(stack.enter_context(self.dispatcher(self.maths)))
                        self.assertTrue(stack.enter_context(self.peer()))
                    proc = stack.enter_context(subprocess.Popen(
                        CHECK + ["check"], cwd=self.home, stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}))
                    self.owned.append(proc.pid)
                    stack.callback(self.owned.remove, proc.pid)
                    if order == "overlap":
                        # Verifier remains alive with incomplete stdin over the tick.
                        proc.stdin.write(packet()[:100])
                        proc.stdin.flush()
                        self.assertIsNone(proc.poll())
                        trace.append((t, self.tick()))
                    remaining = packet()[100:] if order == "overlap" else packet()
                    stdout, _ = proc.communicate(remaining, timeout=8)
                    self.assertEqual(proc.returncode, 0)
                    self.assertFalse(json.loads(stdout)["mac_admitted"])
                    if order == "maths-first":
                        trace.append((t, "admit"))
                if order == "offhost-first":
                    trace.append((t, self.tick()))
            # No synthetic wake was lost or had to wait for a retry.
            self.assertEqual(trace, baseline)
            self.assertEqual(snapshot(self.home), before)
        # Interrupted launch/rollback discards the remote process, never starts
        # an old binary and has no local restoration or re-registration step.
        with subprocess.Popen(CHECK + ["check"], cwd=self.home, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, env={}) as proc:
            proc.stdin.write(packet()[:100])
            proc.stdin.flush()
            proc.kill()
            self.assertEqual(proc.communicate(timeout=5)[0], b"")
        self.assertEqual([(t, self.tick()) for t in wakes], baseline)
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
                self.owned.clear()
                reporter_process.communicate(b"done\n", timeout=5)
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
            self.owned.append(int(leader.stdout.readline()))
            try:
                self.assertEqual(self.tick(), "peer_busy")
            finally:
                self.owned.clear()
                leader.stdin.close()
                self.assertEqual(leader.stdout.read(), b"closed\n")
        self.assertEqual(self.tick(), "admit")


if __name__ == "__main__":
    unittest.main()
