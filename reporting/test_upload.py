"""Local fixtures only: never touch Keychain, private Site, research or a model."""
from contextlib import redirect_stdout
import copy
from email.message import Message
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from export_worker_status import sanitize, uk
import site_credentials as credentials
import upload_worker_status as uploader

TOKEN = "TEST_ONLY_FAKE_SERVICE_TOKEN_0123456789"
REV = "1" * 40
OLD = "2026-12-02T10:00:00+00:00"
NEW = "2026-12-03T10:00:00+00:00"


def snapshot(when=OLD, attempts=1):
    raw = {
        "observed_utc": when, "database_hashes_stable": True,
        "snapshot_checks": {"fixture.py": True}, "source_revision": REV,
        "runtime": "pdac-standing-v3",
        "live": {"settings": {"paused": "1", "pause_reason": "commissioning_failed"}, "jobs": [
            {"key": "a" * 64, "stream": "PCR-001", "action": "source_qualification_v1",
             "state": "verified", "attempts": attempts, "output_checksum_matches": True,
             "output_hash": "b" * 64, "started_at": OLD, "finished_at": OLD,
             "updated_at": OLD}]},
        "predecessor": {"settings": {"paused": "1", "pause_reason": "operator_pause"}, "jobs": []},
        "schedule": {"returncode": 0, "expected_control": True, "expected_action": True,
                     "interval_seconds": 900, "active_count": 0, "runs": 12, "last_exit_code": 0},
        "model-status.json": {"value": {"state": "paused_unprotected_subscription_reserve", "model_calls": 0}},
    }
    return sanitize(raw, REV)


class FakeProvider:
    def __init__(self, token=None, error=None):
        self.token, self.error, self.reads, self.adds = token, error, 0, 0

    def read(self):
        self.reads += 1
        if self.error:
            raise credentials.CredentialError(self.error)
        if self.token is None:
            raise credentials.CredentialError("credential_not_found")
        return self.token

    def add(self, token):
        if self.token is not None:
            raise credentials.CredentialError("credential_already_exists_no_change")
        self.adds += 1
        self.token = token


class FakeTransport:
    def __init__(self, previous=None, *, tamper_readback=False, reject=None):
        self.saved = copy.deepcopy(previous if previous is not None else snapshot())
        self.calls = []
        self.tamper_readback, self.reject = tamper_readback, reject
        self.puts = 0

    def request(self, method, token, body=None):
        if token != TOKEN:
            raise AssertionError("wrong fixture credential")
        self.calls.append(method)
        if self.reject:
            raise uploader.UploadError(self.reject)
        if method == "GET":
            answer = copy.deepcopy(self.saved)
            if self.puts and self.tamper_readback:
                answer["jobs"][0]["attempts"] += 1  # Same timestamp and counts, different evidence.
            return answer
        if method == "PUT":
            self.puts += 1
            self.saved = json.loads(body)
            return {"status": "saved", "observed_at": self.saved["observed_at"]}
        raise AssertionError("unexpected method")


class CredentialTests(unittest.TestCase):
    def test_scope_is_exact_and_site_specific(self):
        scope = {key: (kind, value) for key, kind, value in credentials.NativeKeychain._scope()}
        self.assertEqual(scope["kSecAttrAccount"][1], "appgprj_6b0ff495782c8191abf070b008db3d35")
        self.assertEqual(scope["kSecAttrService"][1], credentials.KEYCHAIN_SERVICE)
        self.assertEqual(scope["kSecAttrSynchronizable"], ("boolean", False))
        self.assertEqual(uploader.ENDPOINT, credentials.SITE_ORIGIN + "/api/worker")

    def test_normal_read_uses_keychain_not_ambient_environment(self):
        provider = FakeProvider(TOKEN)
        got = credentials.read_credential(provider=provider, environ={credentials.TOKEN_ENVIRONMENT: "wrong"})
        self.assertEqual(got, TOKEN)
        self.assertEqual(provider.reads, 1)

    def test_environment_is_explicit_one_shot_only(self):
        provider = FakeProvider(error="must_not_read")
        self.assertEqual(credentials.read_credential(allow_environment=True, provider=provider,
                          environ={credentials.TOKEN_ENVIRONMENT: TOKEN}), TOKEN)
        self.assertEqual(provider.reads, 0)

    def test_keychain_locked_fails_closed_without_provisioning(self):
        provider = FakeProvider(error="keychain_locked_or_interaction_required")
        with self.assertRaises(credentials.CredentialError) as caught:
            credentials.read_credential(provider=provider, environ={})
        self.assertEqual(caught.exception.code, "keychain_locked_or_interaction_required")
        self.assertEqual(provider.adds, 0)

    def test_stdin_provision_reads_back_and_never_prints_token(self):
        provider, output = FakeProvider(), io.StringIO()
        with redirect_stdout(output):
            result = credentials.main(["provision", "--stdin"], stdin=io.StringIO(TOKEN + "\n"), provider=provider)
        self.assertEqual(result, 0)
        self.assertEqual(provider.adds, 1)
        self.assertEqual(provider.reads, 1)
        self.assertNotIn(TOKEN, output.getvalue())
        self.assertTrue(json.loads(output.getvalue())["readback_verified"])

    def test_provision_refuses_duplicate_without_overwrite(self):
        provider, output = FakeProvider(TOKEN), io.StringIO()
        with redirect_stdout(output):
            result = credentials.main(["provision", "--stdin"], stdin=io.StringIO("ANOTHER_FAKE_TOKEN_0123456789"), provider=provider)
        self.assertEqual(result, 1)
        self.assertEqual(provider.token, TOKEN)
        self.assertEqual(provider.adds, 0)
        self.assertEqual(json.loads(output.getvalue())["reason"], "credential_already_exists_no_change")

    def test_invalid_credential_is_never_stored(self):
        provider = FakeProvider()
        for token in ("", TOKEN + "\n", "Bearer " + TOKEN, "x" * 16385):
            with self.assertRaises(credentials.CredentialError):
                credentials.provision_credential(token, provider=provider)
        self.assertEqual(provider.adds, 0)


class UploadTests(unittest.TestCase):
    def test_new_evidence_is_authenticated_before_and_after_single_put(self):
        channel = FakeTransport()
        result = uploader.upload_report(snapshot(NEW, 2), TOKEN, transport=channel)
        self.assertTrue(result["ok"])
        self.assertTrue(result["readback_verified"])
        self.assertEqual(result["observed_at"], NEW)
        self.assertEqual(channel.calls, ["GET", "PUT", "GET"])
        self.assertEqual(channel.saved["counts"]["verified_metadata_jobs"], 1)
        self.assertEqual(len(result["snapshot_sha256"]), 64)

    def test_complete_readback_detects_same_counts_and_time_but_changed_job(self):
        channel = FakeTransport(tamper_readback=True)
        result = uploader.upload_report(snapshot(NEW, 2), TOKEN, transport=channel)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "full_readback_mismatch_no_retry")
        self.assertEqual(channel.calls, ["GET", "PUT", "GET"])
        self.assertEqual(channel.puts, 1)

    def test_duplicate_snapshot_readback_succeeds_without_a_write(self):
        channel = FakeTransport()
        before = copy.deepcopy(channel.saved)
        result = uploader.upload_report(snapshot(), TOKEN, transport=channel)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(channel.calls, ["GET"])
        self.assertEqual(channel.saved, before)

    def test_retimestamped_duplicate_does_not_advance_observation(self):
        channel = FakeTransport()
        incoming = snapshot(NEW)
        incoming["worker"]["timer_launches"] += 1
        incoming["worker"]["active_invocations"] = 1
        result = uploader.upload_report(incoming, TOKEN, transport=channel)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "duplicate_evidence_retains_prior_observation")
        self.assertEqual(channel.calls, ["GET"])
        self.assertEqual(channel.saved["observed_at"], OLD)

    def test_older_snapshot_never_puts(self):
        channel = FakeTransport(snapshot(NEW, 2))
        before = copy.deepcopy(channel.saved)
        result = uploader.upload_report(snapshot(), TOKEN, transport=channel)
        self.assertEqual(result["reason"], "older_snapshot_rejected")
        self.assertEqual(channel.calls, ["GET"])
        self.assertEqual(channel.saved, before)

    def test_same_time_conflict_never_puts(self):
        channel = FakeTransport()
        result = uploader.upload_report(snapshot(OLD, 2), TOKEN, transport=channel)
        self.assertEqual(result["reason"], "same_time_snapshot_conflict")
        self.assertEqual(channel.calls, ["GET"])

    def test_invalid_payload_refused_before_credentials_or_transport(self):
        channel = FakeTransport()
        invalid = snapshot(NEW, 2)
        invalid["patient_payload"] = "TEST_ONLY_SENSITIVE_SENTINEL"
        def forbidden_read():
            raise AssertionError("credential should not be requested")
        result = uploader.upload_report(invalid, transport=channel, credential_reader=forbidden_read)
        self.assertEqual(result["reason"], "invalid_reporting_export")
        self.assertEqual(channel.calls, [])

    def test_missing_credential_does_not_touch_transport(self):
        channel = FakeTransport()
        def missing():
            raise credentials.CredentialError("credential_not_found")
        result = uploader.upload_report(snapshot(NEW, 2), transport=channel, credential_reader=missing)
        self.assertEqual(result["reason"], "credential_not_found")
        self.assertEqual(channel.calls, [])

    def test_redirect_is_refused_without_followup(self):
        with self.assertRaises(uploader.UploadError) as caught:
            uploader.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.example/")
        self.assertEqual(caught.exception.code, "redirect_refused")

    def test_failed_request_has_no_automatic_retry(self):
        channel = FakeTransport(reject="service_credential_not_accepted")
        result = uploader.upload_report(snapshot(NEW, 2), TOKEN, transport=channel)
        self.assertFalse(result["automatic_retry"])
        self.assertEqual(channel.calls, ["GET"])

    def test_canonical_full_comparison_ignores_object_key_order(self):
        channel = FakeTransport()
        incoming = dict(reversed(list(snapshot().items())))
        result = uploader.upload_report(incoming, TOKEN, transport=channel)
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "unchanged")

    def test_cli_safe_error_never_prints_private_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps(snapshot(NEW, 2)))
            def broken(**kwargs):
                raise RuntimeError("Bearer " + TOKEN)
            output = io.StringIO()
            with redirect_stdout(output):
                result = uploader.main([str(path)], credential_reader=broken, transport=FakeTransport())
            self.assertEqual(result, 1)
            self.assertNotIn(TOKEN, output.getvalue())
            self.assertNotIn(str(path), output.getvalue())

    def test_http_transport_fixed_origin_auth_header_and_json_read(self):
        class Response:
            status = 200
            headers = Message()
            headers['Content-Type'] = 'application/json'
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return uploader.ENDPOINT
            def read(self, limit): return b'{"status":"saved"}'
        class Opener:
            def open(self, request, timeout):
                self.request, self.timeout = request, timeout
                return Response()
        transport = uploader.HTTPTransport()
        transport.opener = Opener()
        self.assertEqual(transport.request('PUT', TOKEN, b'{}'), {'status':'saved'})
        request = transport.opener.request
        self.assertEqual(request.full_url, uploader.ENDPOINT)
        self.assertEqual(request.get_header('Oai-sites-authorization'), 'Bearer ' + TOKEN)
        self.assertEqual(transport.opener.timeout, 30)

    def test_auth_error_does_not_copy_native_error_message(self):
        response_body = io.BytesIO(b'TEST_ONLY_PRIVATE_RESPONSE')
        class Opener:
            def open(self, *args, **kwargs):
                raise urllib.error.HTTPError(uploader.ENDPOINT, 401, TOKEN, {}, response_body)
        transport = uploader.HTTPTransport(); transport.opener = Opener()
        with self.assertRaises(uploader.UploadError) as caught:
            transport.request('GET', TOKEN)
        self.assertEqual(str(caught.exception), 'service_credential_not_accepted')
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertTrue(response_body.closed)


if __name__ == '__main__':
    unittest.main()
