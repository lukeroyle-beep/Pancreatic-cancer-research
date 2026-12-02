"""Verify retained source and review identities; performs no scientific analysis.

Run with the existing Phase 1 Python from the repository root. No network,
installed-worker access, outcome parsing or random step. Git reads the retained
initial worker checkpoint because later commissioning changes have separate tests.
"""
import hashlib
import json
from pathlib import Path
import subprocess

INITIAL_WORKER_CHECKPOINT = "c0b117647901535db0cf900f51c79f8d405e1c53"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root):
    checks = []
    manifest = json.loads((root / "imports/bioinformatics-manifest.json").read_text())
    for entry in manifest["files"]:
        path = root / manifest["destination_prefix"] / entry["path"]
        checks.append((str(path.relative_to(root)),
                       path.stat().st_size == entry["size_bytes"]
                       and digest(path) == entry["sha256"]))
    evidence = root / "research/phase2/evidence/milestone-20261202"
    tests = json.loads((evidence / "worker-test-summary.json").read_text())
    for name, expected in tests["source_sha256"].items():
        content = subprocess.check_output(
            ["git", "show", INITIAL_WORKER_CHECKPOINT + ":" + name], cwd=root)
        checks.append((INITIAL_WORKER_CHECKPOINT + ":" + name,
                       hashlib.sha256(content).hexdigest() == expected))
    for name in ("biological-independent-review.json",
                 "pcr004-prism-independent-review.json"):
        review = json.loads((evidence / name).read_text())
        for entry in review["reviewed_files"]:
            checks.append((entry["path"], digest(root / entry["path"]) == entry["sha256"]))
    review = json.loads((evidence / "pcr005-independent-review.json").read_text())
    checks.append((review["report_path"],
                   digest(root / review["report_path"]) == review["report_sha256"]))
    review = json.loads((evidence / "independent-scientific-review.json").read_text())
    for name, expected in review["reviewed_files_sha256"].items():
        checks.append((name, digest(root / name) == expected))
    for receipt, field in (("commissioning-preparation-tests.json", "source_sha256"),
                           ("commissioning-independent-review.json", "reviewed_files_sha256"),
                           ("final-suite.json", "source_sha256")):
        record = json.loads((evidence / receipt).read_text())
        for name, expected in record[field].items():
            checks.append((name, digest(root / name) == expected))
    return {"imported_files": len(manifest["files"]),
            "checks": len(checks), "failures": [p for p, ok in checks if not ok],
            "interpretation": "Identity checks only; not a repeated proof or biological analysis"}


if __name__ == "__main__":
    result = verify(Path.cwd())
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
