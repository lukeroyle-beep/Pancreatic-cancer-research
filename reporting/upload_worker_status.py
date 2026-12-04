#!/usr/bin/env python3
"""Upload a strictly validated export to the fixed owner-private reporting Site.

Normal unattended use reads the exact Site credential from macOS Keychain.
--allow-environment-token explicitly enables one-shot environment compatibility.
No secrets are printed, persisted to files, placed in argv, or sent to redirects.
No acquisition, research execution, model call, scheduling or automatic retry.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

from export_worker_status import validate_report
from site_credentials import CredentialError, SITE_ORIGIN, read_credential, validate_token

ENDPOINT = SITE_ORIGIN + "/api/worker"
MAX_BYTES = 2_000_000


class UploadError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise UploadError("redirect_refused")


def canonical_snapshot(value):
    """Validate before transmission and compare the entire allowlisted object."""
    try:
        validated = validate_report(value)
        result = json.loads(json.dumps(value if validated is None else validated))
        result["jobs"] = sorted(result["jobs"], key=lambda item: item["id"])
        return result
    except (ValueError, TypeError, KeyError, OverflowError):
        raise UploadError("invalid_reporting_export") from None


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def evidence_bytes(report):
    """A repeated timer observation cannot relabel unchanged evidence as new."""
    value = json.loads(json.dumps(report))
    value.pop("observed_at", None)
    value.pop("observed_london", None)
    value["worker"].pop("timer_launches", None)
    value["worker"].pop("active_invocations", None)
    return canonical_bytes(value)


def observation_time(report):
    try:
        value = datetime.fromisoformat(report["observed_at"].replace("Z", "+00:00"))
        if value.tzinfo is None:
            raise ValueError
        return value
    except (KeyError, TypeError, ValueError):
        raise UploadError("invalid_reporting_export") from None


class HTTPTransport:
    def __init__(self):
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(self, method, token, body=None):
        headers = {"OAI-Sites-Authorization": "Bearer " + token, "Cache-Control": "no-cache", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(ENDPOINT, body, headers, method=method)
        try:
            with self.opener.open(request, timeout=30) as response:
                if response.status not in {200, 201}:
                    raise UploadError("unexpected_http_status")
                if response.geturl() != ENDPOINT:
                    raise UploadError("response_origin_mismatch")
                if response.headers.get_content_type() != "application/json":
                    raise UploadError("unexpected_response_type")
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise UploadError("response_too_large")
                try:
                    return json.loads(data)
                except (UnicodeError, ValueError):
                    raise UploadError("invalid_server_response") from None
        except urllib.error.HTTPError as exc:
            # Do not print the URL, response body, request headers or native message.
            reason = {
                400: "export_rejected", 401: "service_credential_not_accepted",
                403: "private_site_access_denied", 409: "snapshot_conflict",
                413: "export_too_large", 429: "rate_limited",
            }.get(exc.code, "http_request_failed")
            try:
                exc.close()
            except Exception:
                pass
            raise UploadError(reason) from None
        except (urllib.error.URLError, OSError, TimeoutError):
            raise UploadError("network_or_tls_unavailable") from None


def _readback(transport, token):
    received = transport.request("GET", token)
    if not isinstance(received, dict):
        raise UploadError("invalid_server_response")
    # Some supported versions wrap the snapshot with upload metadata.
    return canonical_snapshot(received.get("snapshot", received))


def upload_snapshot(report, token, *, transport=None):
    report = canonical_snapshot(report)
    token = validate_token(token)
    body = canonical_bytes(report)
    if len(body) > MAX_BYTES:
        raise UploadError("export_too_large")
    channel = transport or HTTPTransport()
    previous = _readback(channel, token)
    incoming_time, previous_time = observation_time(report), observation_time(previous)
    if incoming_time < previous_time:
        raise UploadError("older_snapshot_rejected")
    if incoming_time == previous_time:
        if canonical_bytes(previous) != body:
            raise UploadError("same_time_snapshot_conflict")
        # Authenticated read already proves this exact observation. No write/retry.
        disposition = "unchanged"
        saved = previous
    else:
        if evidence_bytes(report) == evidence_bytes(previous):
            raise UploadError("duplicate_evidence_retains_prior_observation")
        acknowledgement = channel.request("PUT", token, body)
        if not isinstance(acknowledgement, dict) or acknowledgement.get("status") not in {"saved", "unchanged"} or acknowledgement.get("observed_at") != report["observed_at"]:
            raise UploadError("upload_acknowledgement_mismatch")
        saved = _readback(channel, token)
        if canonical_bytes(saved) != body:
            # Could be a newer concurrent capture. Never blindly resend after ambiguity.
            raise UploadError("full_readback_mismatch_no_retry")
        disposition = acknowledgement["status"]
    return {"ok": True, "status": disposition, "readback_verified": True,
            "observed_at": saved["observed_at"],
            "snapshot_sha256": hashlib.sha256(canonical_bytes(saved)).hexdigest()}


def upload_report(report, token=None, *, transport=None, credential_reader=None):
    """Controller entry point: safe receipt only, with no automatic retry.

    Omit token for the dedicated Keychain item. Passing an existing supported
    token is an explicit in-memory one-shot; it is never stored here.
    """
    try:
        report = canonical_snapshot(report)
        if token is None:
            token = (credential_reader or read_credential)()
        return upload_snapshot(report, token, transport=transport)
    except (UploadError, CredentialError) as exc:
        return {"ok": False, "reason": exc.code, "automatic_retry": False}
    except Exception:
        return {"ok": False, "reason": "upload_or_readback_failed", "automatic_retry": False}


def main(argv=None, *, credential_reader=None, transport=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--allow-environment-token", action="store_true", help="Explicit one-shot use of PDAC_SITE_SERVICE_TOKEN instead of normal Keychain lookup")
    args = parser.parse_args(argv)
    try:
        with args.snapshot.open("rb") as stream:
            body = stream.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise UploadError("export_too_large")
        try:
            report = canonical_snapshot(json.loads(body))
        except (UnicodeError, ValueError):
            raise UploadError("invalid_reporting_export") from None
        # No credential is touched and no data leaves the machine until validation passes.
        token = (credential_reader or read_credential)(allow_environment=args.allow_environment_token)
        result = upload_snapshot(report, token, transport=transport)
        print(json.dumps(result))
        return 0
    except (UploadError, CredentialError) as exc:
        print(json.dumps({"ok": False, "reason": exc.code, "automatic_retry": False}))
        return 1
    except Exception:
        print(json.dumps({"ok": False, "reason": "upload_or_readback_failed", "automatic_retry": False}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
