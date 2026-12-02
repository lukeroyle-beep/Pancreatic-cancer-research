"""Read-only public consistency and optional original-receipt identity checks."""
import argparse
import hashlib
import json
from pathlib import Path


def verify(folder, local=None):
    checks, failures = 0, []

    def read(name, root=folder):
        return json.loads((root / name).read_text())

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def check(name, value):
        nonlocal checks
        checks += 1
        if not value:
            failures.append(name)

    manifest = read("public-manifest.json")["files"]
    excluded = {"public-manifest.json", "verification.json", "controls.json"}
    check("complete public manifest", set(manifest) == {p.name for p in folder.iterdir()
          if p.is_file() and p.name not in excluded})
    for name, expected in manifest.items():
        check("public hash:" + name, (folder / name).is_file() and sha(folder / name) == expected)
    summary, failure = read("summary.json"), read("startup-failure.json")
    pilot, current = summary["pilot"], summary["current"]
    check("source identity", summary["installed_revision"] == pilot["source_revision"])
    check("verified metadata pilot", pilot["verdict"] == "METADATA_RESULT_INDEPENDENTLY_VERIFIED"
          and pilot["job_attempts"] == 1 and pilot["prospective_manifest_precedes_attempt"] is True
          and pilot["biological_result"] is False)
    check("partial coverage retained", summary["pilot_outcome"]["coverage"] == "partial")
    check("no invented natural success", current["natural_cycle_accepted"] is False
          and current["natural_worker_attempts"] == 0 and failure["new_cycle_created"] is False)
    check("startup failure consistent", current["launch_exit_code"] == failure["exit_code"] == 78
          and failure["privacy_service"] == "kTCCServiceSystemPolicyDocumentsFolder")
    check("no new model or spend", current["model_lane"] == "paused"
          and current["model_calls"] == current["additional_spend_gbp"] == 0)
    check("source exclusion not result", read("source-review.json")["new_biological_result"] is False)
    if local is not None:
        for name, item in read("local-evidence-digests.json")["files"].items():
            path = local / name
            check("original hash:" + name, path.is_file() and sha(path) == item["sha256"]
                  and path.stat().st_size == item["bytes"])
        review = read("pilot-independent-metadata-review.json", local)
        for name, value in pilot.items():
            check("original pilot:" + name, review[name] == value)
        result = read("pilot-result.json", local)
        check("original verified result", result["verified"] is True
              and sha(local / "pilot-result.json") == pilot["output_sha256"]
              and result["source_payload_sha256"] == pilot["input_sha256"])
        admission = json.dumps(read("pilot-admission.json", local), sort_keys=True, separators=(",", ":")).encode()
        check("original prospective manifest", hashlib.sha256(admission).hexdigest() == pilot["manifest_sha256"])
        host = read("final-host.json", local)
        check("original current counts", host["live"]["counts"] == {"verified": current["metadata_verified"],
              "queued": current["metadata_queued"]} and host["live"]["attempt_count"] == current["metadata_attempts"])
        check("original latest cycle", host["cycles"]["last"]["id"] == current["latest_persisted_cycle"])
        natural = read("natural-acceptance-review.json", local)
        check("original natural rejection", natural["natural_cycle_accepted"] is False
              and natural["new_natural_job_attempts"] == 0)
        check("original kernel evidence", sha(local / "launchd-unified-log.json") == failure["raw_evidence_sha256"]
              and failure["privacy_service"] in json.dumps(read("launchd-unified-log.json", local)))
    return {"checks": checks, "failures": failures, "original_local_receipts_checked": local is not None,
            "autonomous_execution_accepted": False,
            "scope": "Retained evidence consistency only; no worker, network or scientific analysis executed"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local-receipts", type=Path)
    args = parser.parse_args()
    result = verify(Path(__file__).resolve().parent, args.local_receipts)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
