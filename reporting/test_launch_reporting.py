"""Local-only fake-launchd and synthetic filesystem tests; never dispatch research."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import signal
import subprocess
import sys
import time
import tempfile
import unittest
from unittest.mock import patch
import launch_reporting as hook


class FakeLaunchctl:
    def __init__(self, plist):
        self.plist = plist
        self.arguments = plistlib.loads(plist.read_bytes())["ProgramArguments"]
        self.active = 0
        self.disabled = False
        self.calls = []
        self.fail_bootstrap_once = False

    def __call__(self, *args):
        self.calls.append(args)
        code, stdout = 0, ""
        if args[0] == "print":
            if self.arguments is None: code = 113
            else: stdout = "arguments = {\n" + "\n".join(self.arguments) + "\n}\nactive count = " + str(self.active) + "\n"
        elif args[0] == "bootout":
            self.arguments = None
        elif args[0] == "bootstrap":
            if self.fail_bootstrap_once:
                self.fail_bootstrap_once = False; code = 5
            else: self.arguments = plistlib.loads(self.plist.read_bytes())["ProgramArguments"]
        else: raise AssertionError("Only print, bootout, bootstrap are allowed")
        return subprocess.CompletedProcess(args, code, stdout, "")


class HookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pdac-hook-fixture-")
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / "pdac-standing-v8"; self.root.mkdir()
        self.snapshot = self.root / "snapshot"; self.snapshot.mkdir()
        (self.snapshot / "control.py").write_text("# Synthetic only; never executed.\n")
        self.python = self.base / "python"; self.python.write_bytes(b"fake interpreter identity")
        self.cfg = {"source_revision": "4" * 40, "launch_protocol": "python-entry-v1", "python": str(self.python), "python_sha256": hook.digest(self.python), "snapshot_sha256": {"control.py": hook.digest(self.snapshot / "control.py")}}
        (self.root / "config.json").write_text(json.dumps(self.cfg))
        (self.root / "cycle.lock").touch()
        self.original_args = [str(self.python), "-B", str(self.snapshot / "control.py"), "--root", str(self.root), "scheduled-cycle"]
        self.plist = self.base / "standing.plist"
        self.original_plist = plistlib.dumps({"Label": hook.LABEL, "ProgramArguments": self.original_args, "RunAtLoad": False, "StartInterval": 900, "ProcessType": "Background", "Nice": 10, "EnvironmentVariables": hook.THREADS, "WorkingDirectory": str(self.base), "StandardOutPath": str(self.base / "schedule.json"), "StandardErrorPath": str(self.base / "errors.log")}, sort_keys=False)
        self.plist.write_bytes(self.original_plist); self.plist.with_suffix(".lock").touch()
        self.sources = self.base / "sources"; self.sources.mkdir()
        for name in hook.FILES:
            (self.sources / name).write_bytes(Path(hook.__file__).read_bytes() if name == "launch_reporting.py" else b"# synthetic reporter fixture\n")
        self.folder = self.base / "installed"; self.state = self.base / "state"
        self.run = FakeLaunchctl(self.plist)

    def tearDown(self): self.tmp.cleanup()

    def install(self):
        self.receipt = hook.install(self.root, self.folder, self.state, "b" * 40, plist_path=self.plist, source_dir=self.sources, run=self.run)
        self.manifest = Path(self.receipt["manifest"]); self.manifest_sha = self.receipt["manifest_sha256"]
        self.m = hook.read_manifest(self.manifest, self.manifest_sha)
        return self.receipt

    def launch(self, *, spawn=None, execute=None):
        return hook.launch(self.manifest, self.manifest_sha, entrypoint=self.folder / "launch_reporting.py", spawn_fn=spawn or (lambda *a, **kw: object()), exec_fn=execute or (lambda *a: None))

    def pipe(self):
        r, w = os.pipe(); os.close(w); return r

    def test_install_changes_only_arguments_and_does_not_run_research(self):
        receipt = self.install()
        current = plistlib.loads(self.plist.read_bytes()); original = plistlib.loads(self.original_plist)
        args = current.pop("ProgramArguments"); original.pop("ProgramArguments")
        self.assertEqual(current, original)
        self.assertEqual(args, hook.wrapped_arguments(self.m, self.manifest, self.manifest_sha))
        self.assertEqual((self.folder / "original-launchagent.plist").read_bytes(), self.original_plist)
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)
        self.assertFalse(receipt["manual_research_dispatch"])
        self.assertIn("Restore", receipt["lifecycle_warning"])
        self.assertNotIn("kickstart", [c[0] for c in self.run.calls])

    def test_restore_is_exact_and_idempotent(self):
        self.install(); before_config = (self.root / "config.json").read_bytes()
        result = hook.restore(self.manifest, self.manifest_sha, plist_path=self.plist, run=self.run)
        self.assertTrue(result["exact_original_plist_restored"])
        self.assertEqual(self.plist.read_bytes(), self.original_plist)
        self.assertEqual(self.run.arguments, self.original_args)
        self.assertEqual((self.root / "config.json").read_bytes(), before_config)
        self.assertEqual(hook.restore(self.manifest, self.manifest_sha, plist_path=self.plist, run=self.run)["status"], "already_direct")

    def test_active_worker_refuses_before_files_or_transition(self):
        self.run.active = 1
        with self.assertRaises(ValueError): self.install()
        self.assertFalse(self.folder.exists())
        self.assertEqual([c[0] for c in self.run.calls], ["print"])

    def test_foreign_launcher_refuses_ownership(self):
        self.run.arguments = ["foreign"]
        with self.assertRaises(ValueError): self.install()
        self.assertEqual(self.plist.read_bytes(), self.original_plist)
        self.assertFalse(self.folder.exists())

    def test_busy_cycle_exclusion_refuses_transition(self):
        fd = os.open(self.root / "cycle.lock", os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError): self.install()
        finally: os.close(fd)
        self.assertEqual(self.run.calls, [])

    def test_exec_preserves_exact_research_command_without_research_subprocess(self):
        self.install(); launches = []; executed = []
        self.launch(spawn=lambda args, **kw: launches.append((args, kw)), execute=lambda path, args: executed.append((path, args)))
        self.assertEqual(executed, [(str(self.python), self.original_args)])
        self.assertEqual(launches[0][0][3], "watch")
        self.assertNotIn("scheduled-cycle", launches[0][0])
        self.assertTrue(launches[0][1]["start_new_session"])
        self.assertTrue(launches[0][1]["close_fds"])
        self.assertEqual(launches[0][1]["stdout"], subprocess.DEVNULL)
        self.assertEqual(launches[0][1]["stderr"], subprocess.DEVNULL)

    def test_reporter_start_failure_does_not_stop_original_research(self):
        self.install(); executed = []
        def fail(*a, **kw): raise OSError("private diagnostic must not be exported")
        self.launch(spawn=fail, execute=lambda *args: executed.append(args))
        self.assertEqual(len(executed), 1)
        receipt = (self.state / "launcher-status.json").read_text()
        self.assertIn("reporter_start_failed_research_preserved", receipt)
        self.assertNotIn("private diagnostic", receipt)

    def test_changed_reporter_fails_closed_for_report_but_preserves_research(self):
        self.install(); (self.folder / "upload_worker_status.py").write_text("changed")
        executed=[]; launches=[]
        self.launch(spawn=lambda *a, **k: launches.append(a), execute=lambda *a: executed.append(a))
        self.assertEqual(len(executed), 1); self.assertEqual(launches, [])

    def test_config_source_or_launcher_changes_refuse_unknown_execution(self):
        self.install()
        for path in (self.root / "config.json", self.snapshot / "control.py", self.folder / "launch_reporting.py"):
            original=path.read_bytes(); path.write_bytes(original + b" ")
            try:
                with self.assertRaises(ValueError): self.launch()
            finally: path.write_bytes(original)

    def test_manifest_hash_and_extra_fields_are_rejected(self):
        self.install()
        with self.assertRaises(ValueError): hook.read_manifest(self.manifest, "f" * 64)
        raw = json.loads(self.manifest.read_text()); raw["arbitrary_command"] = ["unsafe"]
        self.manifest.write_bytes(hook.canonical(raw))
        with self.assertRaises(ValueError): hook.read_manifest(self.manifest, hook.digest(self.manifest))

    def test_waiter_starts_reporting_only_after_completion_pipe_eof(self):
        self.install(); calls=[]
        class Proc:
            def wait(self, timeout): return 0
        def spawn(args, **kw): calls.append((args,kw)); return Proc()
        hook.watch(self.manifest, self.manifest_sha, self.pipe(), popen=spawn, entrypoint=self.folder / "launch_reporting.py")
        self.assertEqual(calls[0][0], hook.reporting_arguments(self.m))
        self.assertIn("--source-revision", calls[0][0])
        self.assertEqual(calls[0][1]["stdout"],subprocess.DEVNULL)
        self.assertEqual(json.loads((self.state / "launcher-status.json").read_text())["status"], "reporting_completed")

    def test_completion_timeout_never_starts_reporter(self):
        self.install(); calls=[]
        hook.watch(self.manifest, self.manifest_sha, self.pipe(), popen=lambda *a,**k:calls.append(a), wait_eof=lambda fd, timeout:False, entrypoint=self.folder / "launch_reporting.py")
        self.assertEqual(calls,[])
        self.assertEqual(json.loads((self.state / "launcher-status.json").read_text())["status"], "completion_wait_timed_out")

    def test_report_timeout_kills_only_its_own_group(self):
        self.install()
        class Proc:
            pid=123456
            waits=0
            def wait(self,timeout):
                self.waits+=1
                if self.waits==1:raise subprocess.TimeoutExpired("reporting",timeout)
                return -9
        with patch.object(hook.os,"killpg") as kill:
            hook.watch(self.manifest,self.manifest_sha,self.pipe(),popen=lambda *a,**k:Proc(),entrypoint=self.folder/"launch_reporting.py")
            kill.assert_called_once_with(123456,signal.SIGKILL)
        self.assertEqual(json.loads((self.state/"launcher-status.json").read_text())["status"],"reporting_timed_out")

    def test_bad_completion_descriptor_refuses_reporting(self):
        self.install(); fd=os.open(self.manifest,os.O_RDONLY)
        with self.assertRaises(ValueError):hook.watch(self.manifest,self.manifest_sha,fd,popen=self.fail,entrypoint=self.folder/"launch_reporting.py")

    def test_failed_bootstrap_restores_original_bytes_and_registration(self):
        self.run.fail_bootstrap_once=True
        with self.assertRaisesRegex(RuntimeError,"previous registration restored"):self.install()
        self.assertEqual(self.plist.read_bytes(),self.original_plist)
        self.assertEqual(self.run.arguments,self.original_args)
        self.assertEqual([c[0] for c in self.run.calls].count("bootstrap"),2)
        self.assertNotIn("kickstart",[c[0] for c in self.run.calls])

    def test_changed_wrapper_schedule_cannot_be_unwrapped_as_owned(self):
        self.install(); p=plistlib.loads(self.plist.read_bytes());p["StartInterval"]=1;self.plist.write_bytes(plistlib.dumps(p))
        before=len(self.run.calls)
        with self.assertRaises(ValueError):hook.restore(self.manifest,self.manifest_sha,plist_path=self.plist,run=self.run)
        self.assertEqual(len(self.run.calls),before)

    def test_real_exec_and_pipe_order_with_synthetic_control_only(self):
        # Exercise the original pipe/exec primitives with an explicit fixture
        # driver. The operator entry point itself must now refuse both commands.
        driver = self.sources / "launch_reporting.py"
        driver.write_text(driver.read_text().split('if __name__ == "__main__":')[0] + """
import sys
if __name__ == "__main__":
    path, digest_arg = Path(sys.argv[3]), sys.argv[5]
    if sys.argv[1] == "launch":
        launch(path, digest_arg, exec_fn=os.execv, spawn_fn=subprocess.Popen)
    elif sys.argv[1] == "watch":
        watch(path, digest_arg, int(sys.argv[7]), popen=subprocess.Popen)
    else:
        raise ValueError("unexpected fixture command")
""")
        # This is a tiny invented control script, never a production worker.
        control = self.snapshot / "control.py"
        control.write_text("import os,json,sys\nfrom pathlib import Path\nroot=Path(sys.argv[sys.argv.index('--root')+1])\n(root/'synthetic-control.json').write_text(json.dumps({'pid':os.getpid(),'ppid':os.getppid()}))\nprint('SYNTHETIC_CONTROL_STDOUT')\n")
        self.cfg["python"] = sys.executable
        self.cfg["python_sha256"] = hook.digest(sys.executable)
        self.cfg["snapshot_sha256"] = {"control.py": hook.digest(control)}
        (self.root / "config.json").write_text(json.dumps(self.cfg))
        self.original_args[0] = sys.executable
        p = plistlib.loads(self.original_plist); p["ProgramArguments"] = self.original_args
        self.original_plist = plistlib.dumps(p, sort_keys=False); self.plist.write_bytes(self.original_plist)
        self.run = FakeLaunchctl(self.plist)
        (self.sources / "run_site_reporting.py").write_text("import sys\nfrom pathlib import Path\nr=Path(sys.argv[sys.argv.index('--root')+1]);s=Path(sys.argv[sys.argv.index('--state-dir')+1])\nassert (r/'synthetic-control.json').is_file()\n(s/'synthetic-report-done').write_text('test only')\nprint('SYNTHETIC_REPORTER_STDOUT_MUST_BE_HIDDEN')\n")
        self.install()
        command = hook.wrapped_arguments(self.m, self.manifest, self.manifest_sha)
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stdout, stderr = child.communicate(timeout=5)
        self.assertEqual(child.returncode, 0)
        identity = json.loads((self.root / "synthetic-control.json").read_text())
        self.assertEqual(identity, {"pid": child.pid, "ppid": os.getpid()})
        deadline = time.monotonic()+5
        while not (self.state / "synthetic-report-done").exists() and time.monotonic()<deadline:
            time.sleep(0.02)
        self.assertTrue((self.state / "synthetic-report-done").exists())
        self.assertIn('SYNTHETIC_CONTROL_STDOUT', stdout)
        self.assertNotIn('SYNTHETIC_REPORTER_STDOUT', stdout+stderr)

    def test_snapshot_has_no_installer_mutations(self):
        before={str(p.relative_to(self.root)):hook.digest(p) for p in self.root.rglob('*') if p.is_file()}
        self.install()
        after={str(p.relative_to(self.root)):hook.digest(p) for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before,after)

    def test_symlink_installation_path_rejected(self):
        target=self.base/"target";target.mkdir();link=self.base/"alias";link.symlink_to(target,target_is_directory=True)
        with self.assertRaises(ValueError):hook.install(self.root,link/"new",self.state,"b"*40,plist_path=self.plist,source_dir=self.sources,run=self.run)


if __name__ == "__main__": unittest.main()
