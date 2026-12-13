"""Ownership, custody and cycle recovery with local fixture state only."""
from argparse import Namespace
from contextlib import closing, redirect_stderr
import io
import json
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import control
from pdac import discovery, ledger, runner, standing
from pdac.common import atomic, digest


class StandingTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="pdac-standing-test-")
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.root, self.old = self.home / "current", self.home / "old"
        for root in (self.root, self.old):
            root.mkdir()
            (root / "results").mkdir()
        (self.home / "Library/LaunchAgents").mkdir(parents=True)
        self.path = self.home / "Library/LaunchAgents" / (standing.LABEL + ".plist")
        self.args = [str(self.root / "control"), "scheduled-cycle"]
        self.cfg = {"mode": "fixture", "source_revision": "receipt-head", "predecessor": str(self.old)}
        atomic(self.root / "config.json", self.cfg)
        atomic(self.root / "predecessor.json", {"jobs": []})
        atomic(self.root / "model-status.json", {"state": "paused"})

    def test_unsupported_legacy_cli_does_not_mutate_schedule(self):
        with patch.object(control, "__file__", str(self.root / "snapshot/control.py")), \
                patch("sys.argv", ["control", "--root", str(self.root), "model-status"]), \
                patch.object(runner, "uninstall_launchd") as uninstall, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                control.main()
        self.assertEqual(error.exception.code, 2)
        uninstall.assert_not_called()

    def test_launch_state_distinguishes_absent_owned_foreign_and_unknown(self):
        label = standing.LABEL
        command = f"arguments = {{\n\t{self.args[0]}\n\tscheduled-cycle\n}}\n"
        for code, stdout, stderr, expected in (
            (0, command, "", "owned"),
            (0, command.replace(self.args[0], "/some other runtime/control"), "", "foreign"),
            (0, "unknown launchctl format", "", "unknown"),
            (3, "", f'Could not find service "{label}" in domain for user gui', "absent"),
            (3, "", "Operation not permitted", "unknown"),
        ):
            with self.subTest(expected=expected), patch.object(standing.subprocess, "run", return_value=Namespace(
                returncode=code, stdout=stdout, stderr=stderr,
            )):
                self.assertEqual(standing.launch_state(label, self.args), expected)

    def test_uninstall_preserves_plist_on_unknown_or_unconfirmed_bootout(self):
        saved = plistlib.dumps({"Label": standing.LABEL, "ProgramArguments": self.args})
        self.path.write_bytes(saved)
        with patch.object(Path, "home", return_value=self.home), \
                patch.object(standing.subprocess, "run") as command:
            with patch.object(standing, "launch_state", return_value="unknown"), \
                    patch.object(runner, "pause") as pause:
                with self.assertRaises(ValueError):
                    standing.uninstall(self.root)
                pause.assert_not_called()
                command.assert_not_called()
            with patch.object(standing, "launch_state", side_effect=["owned", "unknown"]):
                with self.assertRaises(RuntimeError):
                    standing.uninstall(self.root)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_install_keeps_owned_plist_on_bootstrap_failure_and_retries(self):
        accepted = {"mode": "real", "paused": False, "released": True, "pilot_verified": True,
                    "counts": {"metadata_qualifications_completed": 1}, "jobs": [{"key": "pilot", "state": "verified", "output_hash": "fixture"}],
                    "last_successful_discovery_uk": "2026-11-29", "installed_revision": "fixture"}
        with patch.object(Path, "home", return_value=self.home), \
                patch.object(runner, "verify_snapshot", return_value=self.cfg), \
                patch.object(standing, "activation_evidence", return_value={"cycle_id": 1, "worker_key": "pilot"}), \
                patch.object(standing, "current_output", return_value=True), \
                patch.object(standing, "check_predecessor"), patch.object(standing, "predecessor_paused", return_value=True), \
                patch.object(standing, "status", return_value=accepted), \
                patch.object(standing.health, "probe", return_value={"healthy": True}):
            with patch.object(standing, "launch_state", return_value="absent"), \
                    patch.object(standing, "bootstrap", side_effect=subprocess.TimeoutExpired("bootstrap", 1)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    standing.install(self.root)
            first = self.path.read_bytes()
            self.assertFalse((self.root / "cutover.json").exists())
            with patch.object(standing, "launch_state", side_effect=["absent", "absent", "owned", "absent"]), \
                    patch.object(standing, "bootstrap") as retry:
                standing.install(self.root)
                retry.assert_called_once_with(self.path)
            self.assertEqual(self.path.read_bytes(), first)
            self.assertTrue(json.loads((self.root / "cutover.json").read_bytes())["new_registered"])

    def test_inherited_or_searchless_pilot_cannot_activate_changed_revision(self):
        with closing(discovery.connect(self.root)) as db:
            base = {"source_revision": "old", "worker": {"status": "verified", "post_health": True, "key": "fixture"},
                    "discovery": {"searches": [{"sha256": "fixture"}]}}
            db.execute("INSERT INTO cycles(started,finished,trigger,receipt) VALUES(0,1,'manual',?)", (json.dumps(base),))
            db.commit()
            with self.assertRaises(ValueError): standing.activation_evidence(self.root, "new")
            base["source_revision"] = "new"
            base["discovery"]["searches"] = []
            db.execute("UPDATE cycles SET receipt=?", (json.dumps(base),)); db.commit()
            with self.assertRaises(ValueError): standing.activation_evidence(self.root, "new")
            base["discovery"]["searches"] = [{"sha256": "fixture"}]
            db.execute("UPDATE cycles SET receipt=?", (json.dumps(base),)); db.commit()
            self.assertEqual(standing.activation_evidence(self.root, "new")["successful_public_searches"], 1)

    def test_predecessor_requires_exact_inventory_and_snapshot_custody(self):
        source = self.old / "snapshot/control.py"
        source.parent.mkdir()
        source.write_text("fixture")
        atomic(self.old / "config.json", {"snapshot_sha256": {"control.py": digest(source)}})
        with closing(ledger.connect(self.old)) as db, db:
            original = {"stream": "PCR-005", "protocol": "fixture", "priority": 0, "action": "rna",
                        "input_sha256": "fixture"}
            ledger.add(db, original, state="blocked")
        atomic(self.root / "predecessor.json", {"root": str(self.old),
                                                  "config_sha256": digest(self.old / "config.json"),
                                                  "jobs": standing.predecessor_jobs(self.old)})
        atomic(self.root / "config.json", {**self.cfg, "predecessor_sha256": digest(self.root / "predecessor.json")})
        self.assertEqual(standing.check_predecessor(self.root), self.old)
        with closing(ledger.connect(self.old)) as db, db:
            ledger.add(db, {**original, "stream": "PCR-002"}, state="blocked")
        with self.assertRaisesRegex(ValueError, "membership or state"):
            standing.check_predecessor(self.root)
        source.write_text("changed")
        with self.assertRaisesRegex(ValueError, "source integrity"):
            standing.check_predecessor(self.root)

    def test_qualified_source_custody_fails_closed_without_new_attempt(self):
        spec = {"stream": "PCR-001", "protocol": "fixture", "priority": 0, "action": "source_qualification_v1",
                "input_sha256": "fixture"}
        with closing(ledger.connect(self.root)) as jobs, closing(discovery.connect(self.root)) as db:
            key = ledger.add(jobs, spec)
            result = self.root / "results" / (key + ".json")
            atomic(result, {"verified": True})
            ledger.finish(jobs, key, "verified", output_hash=digest(result))
            db.execute("INSERT INTO sources(key,job_key,state) VALUES(?,?,?)", ("known-source", key, "admitted"))
            db.commit()
            standing.sync_results(self.root)
            self.assertEqual(db.execute("SELECT state FROM sources").fetchone()[0], "qualified_metadata")
            result.unlink()
            state = standing.status(self.root)
            self.assertEqual(state["counts"]["by_source_state"]["custody_unverified"], 1)
            standing.sync_results(self.root)
            self.assertEqual(db.execute("SELECT state FROM sources").fetchone()[0], "blocked")
            self.assertEqual(jobs.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0)

    def test_abandoned_cycle_receipts_recovered_without_inventing_completion(self):
        now = time.time()
        with closing(discovery.connect(self.root)) as db:
            for trigger in ("launchd", "manual", "launchd"):
                db.execute("INSERT INTO cycles(started,trigger) VALUES(?,?)", (now - 5, trigger))
            db.commit()
        for index, trigger in ((1, "launchd"), (2, "manual")):
            atomic(self.root / "cycles" / f"{index}.json", {"cycle_id": index, "trigger": trigger,
                   "source_revision": self.cfg["source_revision"], "status": "completed", "finished": now - 1})
        self.assertEqual(standing.recover_cycles(self.root, self.cfg["source_revision"]), [1, 2, 3])
        report = standing.status(self.root)
        self.assertEqual(report["counts"]["scheduled_cycles_completed"], 1)
        self.assertEqual(report["counts"]["interrupted_cycles"], 1)
        self.assertEqual(standing.recover_cycles(self.root, self.cfg["source_revision"]), [])

    def test_schedule_command_cannot_enter_a_cycle_even_in_fixture_mode(self):
        command = Namespace(command="scheduled-cycle")
        with patch.object(runner, "verify_snapshot", return_value=self.cfg), patch.object(standing, "cycle") as cycle, \
                patch.dict(standing.os.environ, {"XPC_SERVICE_NAME": standing.LABEL}):
            for parent in (1, 123):
                with patch.object(standing.os, "getppid", return_value=parent):
                    self.assertEqual(standing.command(self.root, command), runner.restart_safety.held())
            cycle.assert_not_called()


if __name__ == "__main__":
    unittest.main()
