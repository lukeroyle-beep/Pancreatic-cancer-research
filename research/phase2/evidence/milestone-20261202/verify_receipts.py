"""Verify retained source and review identities; performs no scientific analysis.

Run with the existing Phase 1 Python from the repository root. No network,
installed-worker access, outcome parsing, subprocess execution or random step.
"""
import hashlib
import json
from pathlib import Path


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
        checks.append((name, digest(root / name) == expected))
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
    return {"imported_files": len(manifest["files"]),
            "checks": len(checks), "failures": [p for p, ok in checks if not ok],
            "interpretation": "Identity checks only; not a repeated proof or biological analysis"}


if __name__ == "__main__":
    result = verify(Path.cwd())
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["failures"]))
