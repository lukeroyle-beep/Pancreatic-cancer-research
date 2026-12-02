"""Synthetic, local-only tests. These records must never enter the deployed Site."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from export_worker_status import sanitize, write_report, uk

REV = "1" * 40


def fixture():
    return {
        "observed_utc": "2026-12-02T10:00:00+00:00", "database_hashes_stable": True,
        "snapshot_checks": {"fixture.py": True}, "source_revision": REV, "runtime": "pdac-standing-v2",
        "live": {"settings": {"paused": "1", "pause_reason": "postflight_health"}, "jobs": [{
            "key": "a" * 64, "stream": "PCR-001", "action": "source_qualification_v1", "state": "verified", "attempts": 2,
            "output_checksum_matches": True, "output_hash": "b" * 64,
            "started_at": "2026-12-01T11:00:00Z", "finished_at": "2026-12-01T11:05:00Z",
            "raw_log": "secret", "patient_id": "never publish", "host": "/Users/private"}]},
        "predecessor": {"settings": {"paused": "1", "pause_reason": "operator_pause"}, "jobs": []},
        "schedule": {"returncode": 0, "expected_control": True, "expected_action": True, "interval_seconds": 900, "active_count": 0, "runs": 257, "last_exit_code": 0},
        "model-status.json": {"value": {"state": "paused_unprotected_subscription_reserve", "model_calls": 0}},
    }


class ExportTests(unittest.TestCase):
    def test_whitelist_drops_unapproved_content(self):
        report = sanitize(fixture(), REV)
        text = json.dumps(report)
        for forbidden in ("raw_log", "patient_id", "secret", "/Users/private", '"host"'):
            self.assertNotIn(forbidden, text)

    def test_retry_is_one_logical_result(self):
        report = sanitize(fixture(), REV)
        self.assertEqual(report["counts"]["verified_metadata_jobs"], 1)
        self.assertEqual(report["jobs"][0]["attempts"], 2)

    def test_exact_duplicate_does_not_double_count(self):
        raw = fixture(); raw["live"]["jobs"].append(copy.deepcopy(raw["live"]["jobs"][0]))
        self.assertEqual(sanitize(raw, REV)["counts"]["verified_metadata_jobs"], 1)

    def test_conflicting_duplicate_fails_closed(self):
        raw = fixture(); row = copy.deepcopy(raw["live"]["jobs"][0]); row["attempts"] = 3; raw["live"]["jobs"].append(row)
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_bad_output_hash_refuses_verified_claim(self):
        raw = fixture(); raw["live"]["jobs"][0]["output_checksum_matches"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_inconsistent_capture_rejected(self):
        raw = fixture(); raw["database_hashes_stable"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_modified_installed_source_rejected(self):
        raw = fixture(); raw["snapshot_checks"]["fixture.py"] = False
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_unknown_action_never_forwards_payload(self):
        raw = fixture(); raw["live"]["jobs"][0]["action"] = "sensitive:payload"
        with self.assertRaises(ValueError): sanitize(raw, REV)

    def test_timer_success_does_not_release_pause(self):
        report = sanitize(fixture(), REV)
        self.assertEqual(report["worker"]["state"], "paused")
        self.assertEqual(report["next_target"]["state"], "queued_behind_pause")
        self.assertIsNone(report["observation_interval_seconds"])

    def test_absent_timer_does_not_assert_global_absence(self):
        raw = fixture(); raw["schedule"] = {"returncode": 113, "service_not_found": True}
        report = sanitize(raw, REV)
        self.assertEqual(report["worker"]["timer_observation"], "queried_service_not_found")
        self.assertIsNone(report["worker"]["active_invocations"])

    def test_failed_commissioning_is_not_activation(self):
        raw = fixture(); raw["runtime"] = "pdac-standing-v3"
        raw["commissioning.json"] = {"status": "failed_paused", "cycle": {"status": "partial", "worker": {"status": "verified", "post_health": True}}}
        report = sanitize(raw, REV)
        self.assertEqual(report["next_target"]["state"], "queued_behind_failed_commissioning")
        self.assertTrue(report["commissioning"]["selected_output_verified"])
        self.assertEqual(report["worker"]["state"], "paused")

    def test_gmt_and_bst(self):
        self.assertTrue(uk("2026-12-02T10:00:00Z").endswith("10:00:00 GMT"))
        self.assertTrue(uk("2026-06-02T10:00:00Z").endswith("11:00:00 BST"))

    def test_newer_snapshot_updates_without_counting_retry_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "snapshot.json"
            old = sanitize(fixture(), REV); write_report(old, output)
            raw = fixture(); raw["observed_utc"] = "2026-12-02T11:00:00+00:00"; raw["live"]["jobs"][0]["attempts"] = 3
            newer = sanitize(raw, REV); write_report(newer, output)
            stored = json.loads(output.read_text())
            self.assertEqual(stored["observed_at"], newer["observed_at"])
            self.assertEqual(stored["counts"]["verified_metadata_jobs"], 1)
            self.assertEqual(stored["jobs"][0]["attempts"], 3)

    def test_failed_old_or_conflicting_refresh_preserves_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "snapshot.json"
            old = sanitize(fixture(), REV); write_report(old, output); before = output.read_bytes()
            stale = copy.deepcopy(old); stale["observed_at"] = "2026-12-01T10:00:00+00:00"
            with self.assertRaises(ValueError): write_report(stale, output)
            self.assertEqual(before, output.read_bytes())
            conflict = copy.deepcopy(old); conflict["counts"]["verified_metadata_jobs"] = 99
            with self.assertRaises(ValueError): write_report(conflict, output)
            self.assertEqual(before, output.read_bytes())


if __name__ == "__main__": unittest.main()
