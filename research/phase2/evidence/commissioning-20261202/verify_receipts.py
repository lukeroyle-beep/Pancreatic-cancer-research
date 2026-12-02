"""Offline receipt identity audit; no runtime, network or scientific computation.

Run from any directory with the existing Phase 1 Python. The SHA manifest is
repository evidence, not a signature or independent proof of a live observation.
"""
import hashlib
import json
from pathlib import Path


def verify(folder):
    failures = []
    checks = 0

    def check(label, condition):
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(label)

    def read(name):
        return json.loads((folder / name).read_text())

    def sha(name):
        return hashlib.sha256((folder / name).read_bytes()).hexdigest()

    manifest = read("receipt-manifest.json")
    for name, expected in manifest["files"].items():
        check(name, (folder / name).is_file() and sha(name) == expected)
    pilot = read("commission-output.json")
    terminal = read("commissioning-final.json")
    cycle = read("cycle-152.json")
    review = read("terminal-independent-review.json")
    approval = read("owner-approval.json")
    disposition = read("owner-disposition.json")
    preparation = read("preparation-execution.json")
    stop = read("commission-stop.json")
    result = read("selected-result.json")
    admission = read("selected-admission.json")
    selected = pilot["selected_job"]
    check("approved revision", approval["source_commit"] == disposition["new_revision"]
          == pilot["source_revision"] == preparation["new_revision"])
    canonical_disposition = json.dumps(disposition, sort_keys=True, separators=(",", ":")).encode()
    check("canonical disposition identity", hashlib.sha256(canonical_disposition).hexdigest()
          == pilot["disposition_sha256"])
    check("embedded disposition", disposition == pilot["disposition"])
    check("preparation bytes", sha("preparation-file.json") == pilot["preparation_sha256"])
    check("preparation stdout equals file", preparation == read("preparation-file.json"))
    check("embedded cycle", cycle == pilot["cycle"] == terminal["cycle"])
    check("failed pilot", pilot["status"] == terminal["status"] == "failed_paused")
    check("partial commissioning", cycle["status"] == "partial" and cycle["trigger"] == "commissioning")
    check("guarded stop", stop == {"quiescent": True, "schedule_absent": True,
                                  "status": "commissioning_stopped_paused"})
    check("output identity", sha("selected-result.json") == review["new_metadata_result"]["output_sha256"])
    check("input identity", result["source_payload_sha256"] == selected["spec"]["input_sha256"])
    check("selected job", selected["key"] == review["new_metadata_result"]["job_key"])
    check("protocol identity", selected["spec"]["protocol"].split(":")[1] == admission["protocol_sha256"])
    check("source identity", result["source_metadata"]["source_id"] == review["new_metadata_result"]["source_id"])
    check("result verified", result["verified"] is True)
    check("not activation", review["activation_eligible"] is False and review["natural_cycle_performed"] is False)
    check("no retry authority", review["retry_authorized"] is False)
    check("no model calls or spend", pilot["model_calls"] == cycle["model_calls"] == 0
          and pilot["additional_spend_gbp"] == cycle["additional_spend_gbp"] == 0)
    check("source-review output correction", read("new-lead-review.json")["worker_output_reference"]["output_sha256"]
          == sha("selected-result.json"))
    return {"checks": checks, "failures": failures,
            "interpretation": "Offline receipt identities only; no repeated worker action or biological result"}


if __name__ == "__main__":
    result = verify(Path(__file__).resolve().parent)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
