"""Restart-contract tests: synthetic files, fake launchctl, no data or network."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import export_worker_status as exporter
import launch_reporting as launcher
import test_launch_reporting as fixtures


class RestartCompatibilityTests(unittest.TestCase):
    def test_new_worker_revision_is_not_admitted_by_old_exporter(self):
        # A merged revision is not an installed/exporter-approved revision.
        for revision in ("c647e5c797afe8cfb5d1f6abeb3eb2342bc74853", "a" * 40):
            with self.subTest(revision=revision), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "pdac-standing-v8"
                root.mkdir()
                config = root / "config.json"
                config.write_text(json.dumps({"source_revision": revision}))
                before = config.read_bytes()
                with patch.object(exporter.sqlite3, "connect", side_effect=AssertionError("no DB access")):
                    with self.assertRaisesRegex(ValueError, "unreviewed v8 revision/configuration"):
                        exporter.capture(root, run=self.fail)
                self.assertEqual(config.read_bytes(), before)
                self.assertEqual([p.name for p in root.iterdir()], ["config.json"])

    def test_same_revision_with_wrong_config_is_not_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pdac-standing-v8"
            root.mkdir()
            (root / "config.json").write_text(json.dumps({"source_revision": exporter.V8_REVISION}))
            with patch.object(exporter.sqlite3, "connect", side_effect=AssertionError("no DB access")):
                with self.assertRaisesRegex(ValueError, "unreviewed v8 revision/configuration"):
                    exporter.capture(root, run=self.fail)

    def test_changed_worker_cannot_use_old_launcher_or_rollback_identity(self):
        fixture = fixtures.HookTests()
        fixture.setUp()
        try:
            fixture.install()
            cfg = dict(fixture.cfg, source_revision="a" * 40)
            (fixture.root / "config.json").write_text(json.dumps(cfg))
            calls = []
            with self.assertRaisesRegex(ValueError, "frozen configuration changed"):
                fixture.launch(spawn=lambda *a, **k: calls.append("spawn"),
                               execute=lambda *a: calls.append("exec"))
            before = fixture.plist.read_bytes()
            count = len(fixture.run.calls)
            with self.assertRaisesRegex(ValueError, "frozen configuration changed"):
                launcher.restore(fixture.manifest, fixture.manifest_sha,
                                 plist_path=fixture.plist, run=fixture.run)
            self.assertEqual(calls, [])
            self.assertEqual(len(fixture.run.calls), count)
            self.assertEqual(fixture.plist.read_bytes(), before)
        finally:
            fixture.tearDown()


if __name__ == "__main__":
    unittest.main()
