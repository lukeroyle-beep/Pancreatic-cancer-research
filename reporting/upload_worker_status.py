#!/usr/bin/env python3
"""Upload an exported report to the fixed private Site; never follow redirects.

Obtain supported Site service access separately. Keep PDAC_SITE_SERVICE_TOKEN in
process memory/environment only. No token is printed or written by this script.
This uploader does not collect data or schedule work.
"""
import argparse
import json
import os
from pathlib import Path
import urllib.request

ENDPOINT = "https://pancreatic-cancer-research-luke.luke-royle.chatgpt.site/api/worker"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirect refused")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    token = os.environ.get("PDAC_SITE_SERVICE_TOKEN")
    if not token:
        print(json.dumps({"ok": False, "reason": "supported_site_service_access_required"}))
        return 1
    try:
        body = args.snapshot.read_bytes()
        report = json.loads(body)
        if report.get("schema_version") != 1 or report.get("source_kind") != "sanitized_local_readonly_snapshot" or report.get("capture_verified") is not True:
            raise ValueError("requires verified exporter output")
        # Local exporter whitelist is the primary boundary; these reject common mistakes.
        for forbidden in (b"/Users/", b"credentials", b"patient_id", b"Authorization", b"api_key", b"raw_log"):
            if forbidden.lower() in body.lower():
                raise ValueError("unsafe input")
        opener = urllib.request.build_opener(NoRedirect())
        headers = {"OAI-Sites-Authorization": "Bearer " + token, "Content-Type": "application/json"}
        with opener.open(urllib.request.Request(ENDPOINT, body, headers, method="PUT"), timeout=30) as response:
            if response.status not in {200, 201, 204}:
                raise ValueError("upload was not accepted")
            response.read(1000000)
        with opener.open(urllib.request.Request(ENDPOINT, headers={"OAI-Sites-Authorization": "Bearer " + token, "Cache-Control": "no-cache"}), timeout=30) as response:
            received = json.load(response)
        # Hosted API may wrap the snapshot to attach upload metadata.
        saved = received.get("snapshot", received)
        if saved.get("observed_at") != report["observed_at"] or saved.get("counts") != report["counts"]:
            raise ValueError("readback mismatch")
        print(json.dumps({"ok": True, "readback_verified": True, "observed_at": report["observed_at"]}))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error_type": type(exc).__name__, "reason": "upload_or_readback_failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
