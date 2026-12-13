"""End-to-end synthetic proof of the reviewed submit -> worker -> verify path."""
import json
from pathlib import Path
import subprocess
import sys

from pdac import runner, health, ledger
from pdac.common import atomic, digest, read

SOURCE = Path(__file__).resolve().parents[1]


def test_submitted_published_control_runs_once_and_metadata_stays_distinct(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "probe", lambda *a, **k: {"healthy": True, "reasons": [], "fixture_probe": True})
    monkeypatch.setattr(health, "resources", lambda *a, **k: {"pressure": 1, "available_percent": 50,
        "free_bytes": 40_000_000_000, "rss_bytes": 10_000_000, "runtime_bytes": 1_000_000})
    prior = tmp_path / "old"
    runner.initialize(prior, SOURCE, "fixture")
    runner.resume(prior)
    assert runner.dispatch(prior)["status"] == "verified"
    old_receipt = runner.status(prior)
    root = tmp_path / "successor"
    runner.initialize(root, SOURCE, "fixture", predecessor=prior)
    runner.resume(root)
    assert runner.status(root)["jobs"] == []  # no migration reseed
    assignment = {"schema_version": 1, "assignment_type": "published_control_replication",
        "protocol_version": "pcr005-archived-v1", "question_id": "pcr005-lockeddesign-paired-success",
        "question": "Reproduce the locked control on invented paired outcomes", "stream": "PCR-005",
        "inputs": [{"role": "archive", "source_id": "10.5281/zenodo.20266458", "format": "reviewed_rna_archive",
                    "sha256": digest(SOURCE / "fixtures/rna.csv"), "size_bytes": (SOURCE / "fixtures/rna.csv").stat().st_size}]}
    path = tmp_path / "assignment.json"
    atomic(path, assignment)
    argv = [sys.executable, "-B", str(root / "snapshot/control.py"), "--root", str(root), "submit", "--assignment", str(path)]
    first = json.loads(subprocess.run(argv, check=True, capture_output=True, text=True).stdout)
    assert first["enqueued"] is True
    assert runner.dispatch(root)["status"] == "verified"
    result = root / "results" / (first["key"] + ".json")
    assert read(result)["kind"] == "fixture"
    assert read(result)["analysis"]["difference_pp_locked_minus_random"] == 20
    before = (digest(result), result.stat().st_mtime_ns)
    assignment["question"] = "Rephrased question cannot rerun completed work"
    atomic(path, assignment)
    duplicate = json.loads(subprocess.run(argv, check=True, capture_output=True, text=True).stdout)
    assert duplicate["key"] == first["key"] and not duplicate["enqueued"]
    assert runner.dispatch(root) == {"status": "idle"}
    assert (digest(result), result.stat().st_mtime_ns) == before
    assert runner.status(root)["jobs"][0]["attempts"] == 1
    assert runner.status(prior) == old_receipt
