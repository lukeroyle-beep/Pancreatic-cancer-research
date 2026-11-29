import concurrent.futures
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from pdac import model_guard as gate


VALID = b'{"next_step":"audit_public_metadata","evidence":"proposal_only"}'
QUESTION = gate.FixtureQuestion("PCR-001", "missingness")
OTHER = gate.FixtureQuestion("PCR-002", "batch_effect")


def quota(now, used=40):
    return {"rateLimitsByLimitId": {"codex": {
        "limitId": "codex",
        "primary": {"usedPercent": 1, "windowDurationMins": 300, "resetsAt": int(now) + 60},
        "secondary": {"usedPercent": used, "windowDurationMins": 10080, "resetsAt": int(now) + 900},
    }}}


class ModelGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="pdac-model-guard-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "model-fixture-only").touch()
        self.generation = gate.set_fixture_pause(self.root, False)

    def submit(self, question=QUESTION, evidence=None, transport=None, timeout=0.2):
        now = time.time()
        return gate.exercise_fixture(
            self.root, question, evidence or gate.FixtureEvidence(quota(now), now),
            self.generation, transport or gate.FixtureTransport(VALID), timeout=timeout,
        )

    def attempt_count(self):
        with sqlite3.connect(self.root / "model-fixture.sqlite3") as db:
            return db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]

    def test_weekly_selected_by_exact_duration_in_either_position(self):
        now = time.time()
        payload = quota(now)
        meter = payload["rateLimitsByLimitId"]["codex"]
        meter["primary"], meter["secondary"] = meter["secondary"], meter["primary"]
        status, reason = gate._weekly_remaining(payload, "codex", now, now)
        self.assertIsNone(reason)
        self.assertEqual(status["remaining_percent"], 60)
        meter["secondary"] = meter["primary"]
        self.assertEqual(gate._weekly_remaining(payload, "codex", now, now)[1], "weekly_bucket_unverified")

    def test_signal_and_reserve_fail_closed(self):
        now = time.time()
        for used in (75, 79, 80, 90):
            with self.subTest(used=used):
                evidence = gate.FixtureEvidence(quota(now, used), now)
                self.assertEqual(self.submit(evidence=evidence)["state"], "weekly_below_conservative_reserve")
        evidence = gate.FixtureEvidence(quota(now), now - 61)
        self.assertEqual(self.submit(evidence=evidence)["state"], "weekly_observation_stale")
        evidence = gate.FixtureEvidence(quota(now), now + 60)
        self.assertEqual(self.submit(evidence=evidence)["state"], "weekly_observation_stale")
        for extra in ({"resetsAt": int(now)-1}, {"resetsAt": int(now)+700000},
                      {"usedPercent": True}, {"usedPercent": 101}):
            with self.subTest(extra=extra):
                payload = quota(now)
                payload["rateLimitsByLimitId"]["codex"]["secondary"].update(extra)
                self.assertEqual(self.submit(evidence=gate.FixtureEvidence(payload, now))["state"],
                                 "weekly_bucket_unverified")
        payload = quota(now)
        payload["rateLimitsByLimitId"]["codex"]["rateLimitReachedType"] = "rate_limit_reached"
        self.assertEqual(self.submit(evidence=gate.FixtureEvidence(payload, now))["state"], "limit_or_spend_control")
        self.assertEqual(self.attempt_count(), 0)

    def test_missing_or_wrong_meter_and_legacy_only_do_not_authorize(self):
        now = time.time()
        payload = quota(now)["rateLimitsByLimitId"]["codex"]
        for envelope in ({"rateLimits": payload}, {"rateLimitsByLimitId": {"other": payload}},
                         {"rateLimitsByLimitId": {"codex": {**payload, "limitId": "other"}}}):
            self.assertEqual(self.submit(evidence=gate.FixtureEvidence(envelope, now))["state"],
                             "weekly_bucket_unverified")
        self.assertEqual(self.attempt_count(), 0)

    def test_exact_model_effort_tier_and_absence_of_tools(self):
        now = time.time()
        baseline = gate.FixtureEvidence(quota(now), now)
        for overrides in ({"subscription": False}, {"model": "replacement"}, {"effort": "low"},
                          {"tier": "fast"}, {"tools_available": ("shell",)}):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.submit(evidence=replace(baseline, **overrides))["state"],
                                 "fixture_execution_unverified")
        self.assertEqual(self.attempt_count(), 0)
        with patch.object(gate.FixtureTransport, "propose", autospec=True, return_value=VALID) as expected:
            self.assertEqual(self.submit()["state"], "fixture_proposal_ready")
            _, request, remaining = expected.call_args.args
        self.assertEqual((request["model"], request["effort"], request["tier"]),
                         ("gpt-6.2-sol", "medium", "standard"))
        self.assertEqual(request["tools"], [])
        self.assertTrue(all(request[key] is False for key in ("network", "files", "connectors")))
        self.assertEqual(request["input"], {"workstream": "PCR-001", "method": "missingness"})
        self.assertFalse(request["output_schema"]["additionalProperties"])
        self.assertEqual(set(request["output_schema"]["required"]), {"next_step", "evidence"})
        self.assertLessEqual(remaining, gate.MAX_TURN_SECONDS)

    def test_request_identity_has_no_free_text_or_timestamp_and_always_deduplicates(self):
        proposal = self.submit()
        self.assertEqual(proposal["proposal"], {"next_step": "audit_public_metadata", "evidence": "proposal_only"})
        self.assertEqual(proposal["model_calls"], 0)
        with self.assertRaises(ValueError):
            gate.FixtureQuestion("PCR-001", "can we audit missingness again")
        with patch.object(gate.time, "time", return_value=time.time() + 30 * gate.DAY_SECONDS):
            same_question = gate.FixtureQuestion(method="missingness", workstream="PCR-001")
            self.assertEqual(self.submit(question=same_question)["state"], "duplicate_methods_question")
        self.assertEqual(self.attempt_count(), 1)

    def test_rolling_limits_and_failed_reservation_survive_restart(self):
        now = time.time()
        day = gate.DAY_SECONDS
        self.assertEqual(self.submit(transport=gate.FixtureTransport(VALID, fail=True))["state"],
                         "fixture_transport_failure")
        self.assertEqual(self.submit(OTHER)["state"], "fixture_attempt_budget_exhausted")
        for elapsed, question, state in (
            (day + 1, OTHER, "fixture_proposal_ready"),
            (2 * day + 2, gate.FixtureQuestion("PCR-003", "external_validation"), "fixture_proposal_ready"),
            (3 * day + 3, gate.FixtureQuestion("PCR-004", "missingness"), "fixture_attempt_budget_exhausted"),
            (7 * day + 5, gate.FixtureQuestion("PCR-004", "missingness"), "fixture_proposal_ready"),
        ):
            with patch.object(gate.time, "time", return_value=now + elapsed):
                self.assertEqual(self.submit(question)["state"], state)
        self.assertEqual(self.attempt_count(), 4)

    def test_timeout_spends_without_retry_and_false_evidence_is_rejected(self):
        reply = self.submit(transport=gate.FixtureTransport(VALID, delay=1), timeout=0.01)
        self.assertEqual(reply, {"state": "fixture_timeout", "fixture_attempts": 1, "model_calls": 0})
        self.assertEqual(self.submit()["state"], "duplicate_methods_question")
        with patch.object(gate.time, "time", return_value=time.time() + gate.DAY_SECONDS + 1):
            only_claim = gate.FixtureTransport(b'{"next_step":"audit_public_metadata","evidence":"experimental"}')
            self.assertEqual(self.submit(OTHER, transport=only_claim)["state"], "fixture_invalid_proposal")
        for bad in (b'{"next_step":[],"evidence":"proposal_only"}',
                    b'{"next_step":"audit_public_metadata","evidence":"proposal_only","evidence":"proposal_only"}',
                    b'{"next_step":"audit_public_metadata","evidence":"proposal_only","claim":"cure"}',
                    b" " * 1025):
            with self.assertRaises(ValueError):
                gate._parse_proposal(bad)
        with self.assertRaises(ValueError):
            self.submit(timeout=301)

    def test_newer_pause_or_resume_invalidates_admission_snapshot(self):
        gate.set_fixture_pause(self.root, True)
        self.assertEqual(self.submit()["state"], "fixture_paused_or_superseded")
        gate.set_fixture_pause(self.root, False)
        self.assertEqual(self.submit()["state"], "fixture_paused_or_superseded")
        self.assertEqual(self.attempt_count(), 0)

    def test_atomic_reservations_across_connections(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.submit, QUESTION, None, gate.FixtureTransport(VALID, delay=0.08))
            second = pool.submit(self.submit, OTHER, None, gate.FixtureTransport(VALID, delay=0.08))
            states = [first.result()["state"], second.result()["state"]]
        self.assertEqual(states.count("fixture_proposal_ready"), 1)
        self.assertTrue(set(states) <= {"fixture_proposal_ready", "fixture_attempt_in_progress",
                                        "fixture_attempt_budget_exhausted"})
        self.assertEqual(self.attempt_count(), 1)

    def test_pause_during_fixture_discards_a_previously_admitted_proposal(self):
        transport = gate.FixtureTransport(VALID, delay=0.1)
        with concurrent.futures.ThreadPoolExecutor() as pool:
            result = pool.submit(self.submit, QUESTION, None, transport, 0.25)
            end = time.monotonic() + 0.2
            while self.attempt_count() == 0 and time.monotonic() < end:
                time.sleep(0.005)
            self.assertEqual(self.attempt_count(), 1)
            gate.set_fixture_pause(self.root, True)
            self.assertEqual(result.result(), {"state": "fixture_paused_or_superseded",
                                               "fixture_attempts": 1, "model_calls": 0})

    def test_live_reader_has_a_single_bounded_deadline(self):
        cli = self.root / "hanging-codex"
        cli.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n")
        cli.chmod(0o700)
        started = time.monotonic()
        with patch.object(gate.shutil, "which", return_value=str(cli)), patch.object(gate, "MAX_READ_SECONDS", 0.05):
            status = gate.refresh(self.root)
        self.assertEqual(status["state"], gate.PRODUCTION_STATE)
        self.assertEqual(status["telemetry"], "initialization_unavailable")
        self.assertLess(time.monotonic() - started, 2)

    def test_read_transport_reports_only_allowlisted_summary_and_stays_paused(self):
        cli = self.root / "fixture-codex"
        request_log = self.root / "requests"
        rpc_results = {
            "initialize": {},
            "account/read": {"account": {"type": "chatgpt", "email": "synthetic-person@example.invalid", "planType": "synthetic-plan"}},
            "model/list": {"data": [{"id": gate.MODEL, "model": gate.MODEL, "hidden": False,
                                     "supportedReasoningEfforts": [{"reasoningEffort": "medium"}],
                                     "defaultServiceTier": "default"}]},
            "account/rateLimits/read": quota(time.time()),
        }
        cli.write_text(
            f"#!{sys.executable}\n"
            "import json, sys\n"
            f"results = {rpc_results!r}\n"
            "for line in sys.stdin:\n"
            " request = json.loads(line)\n"
            f" with open({str(request_log)!r}, 'a') as log:\n"
            "  log.write(request['method'] + '\\n')\n"
            " if 'id' in request:\n"
            "  print(json.dumps({'id': request['id'], 'result': results[request['method']]}), flush=True)\n"
        )
        cli.chmod(0o700)
        with patch.object(gate.shutil, "which", return_value=str(cli)):
            status = gate.refresh(self.root)
        self.assertEqual(request_log.read_text().splitlines(),
                         ["initialize", "initialized", "account/read", "model/list", "account/rateLimits/read"])
        self.assertEqual(status["state"], gate.PRODUCTION_STATE)
        self.assertEqual(status["telemetry"], "weekly_observed")
        self.assertEqual(status["weekly_windows"][0]["remaining_percent"], 60)
        self.assertTrue(status["subscription_observed"])
        self.assertTrue(status["model_visible"])
        self.assertTrue(status["medium_advertised"])
        self.assertTrue(status["standard_advertised"])
        self.assertFalse(status["weekly_model_bucket_verified"])
        self.assertEqual(status["model_calls"], 0)
        self.assertNotIn("synthetic", json.dumps(status))


if __name__ == "__main__":
    unittest.main()
