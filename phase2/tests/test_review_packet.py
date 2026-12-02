"""Invented metadata with provider-shaped receipts; no live source acquisition."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3

import pytest

from pdac import admission, discovery, ledger, qualification, review_packet
from pdac.common import atomic, canonical, digest, key_for, read
from test_admission import geo, runtime

SOURCE = Path(__file__).resolve().parents[1]


def fixture(tmp_path):
    root = runtime(tmp_path, mode="real")
    shutil.copyfile(SOURCE / "discovery-baseline.json", root / "snapshot/discovery-baseline.json")
    config = read(root / "config.json")
    config.update(source_revision="a" * 40)
    config["snapshot_sha256"]["discovery-baseline.json"] = digest(root / "snapshot/discovery-baseline.json")
    atomic(root / "config.json", config)
    (root / "results").mkdir()
    discovery.seed(root)
    with closing(discovery.connect(root)) as db, db:
        db.execute("DELETE FROM sources")
    with closing(ledger.connect(root)):
        pass
    return root


def acquire(root, number=123, stream="PCR-001", extra=""):
    identifier = f"GSE{number}"
    with closing(discovery.connect(root)) as db:
        key = discovery.add_source(db, {
            "stream": stream, "kind": "geo", "identifier": identifier,
            "question": "Which declared source metadata are available?",
            "priority": 1, "next_action": "Qualify public metadata",
        })
        row = db.execute("SELECT * FROM sources WHERE key=?", (key,)).fetchone()
        result = discovery.retrieve_source(root, db, row,
            lambda _url: geo(extra).replace(b"GSE123", identifier.encode()))
        assert result["sha256"]
        return key


def complete(root, key):
    with closing(discovery.connect(root)) as db:
        row = dict(db.execute("SELECT * FROM sources WHERE key=?", (key,)).fetchone())
    candidate = {"id": key, **{name: row[name] for name in (
        "stream", "source_id", "blob_sha", "bytes", "format", "question")}}
    receipt = admission.admit_assignment(root, review_packet.assignment_for(candidate))
    manifest = read(root / "admissions" / (receipt["scientific_key"] + ".json"))
    output = root / "results" / (receipt["key"] + ".json")
    atomic(output, qualification.execute_qualification(root, manifest))
    with closing(ledger.connect(root)) as db:
        ledger.finish(db, receipt["key"], "verified", output_hash=digest(output))
    with closing(discovery.connect(root)) as db, db:
        db.execute("UPDATE sources SET state='qualified_metadata',job_key=? WHERE key=?", (receipt["key"], key))
    return receipt


def test_packet_has_all_streams_real_custody_and_no_outcome_narrative(tmp_path, monkeypatch):
    root = fixture(tmp_path)
    done = complete(root, acquire(root))
    candidate_key = acquire(root, 124, "PCR-002")
    # The packet must not call helpers that initialize/update either ledger.
    monkeypatch.setattr(discovery, "connect", lambda *_: pytest.fail("mutating programme connection"))
    monkeypatch.setattr(ledger, "connect", lambda *_: pytest.fail("mutating jobs connection"))
    before = {p.relative_to(root): digest(p) for p in root.rglob("*") if p.is_file()}
    packet = review_packet.build_packet(root, now=100)
    content = packet["content"]
    assert [s["id"] for s in content["streams"]] == list(review_packet.STREAMS)
    assert packet["packet_id"] == key_for(content)
    assert packet["runtime_binding"]["config_sha256"] == digest(root / "config.json")
    assert "MASKED_TEST_SENTINEL" not in canonical(packet).decode()
    assert content["counts"]["verified_metadata"] == {"eligible": 1, "selected": 1, "omitted": 0}
    assert content["counts"]["candidates"] == {"eligible": 1, "selected": 1, "omitted": 0}
    candidate, = content["candidates"]
    assert candidate["id"] == candidate_key
    cited = {item["id"]: item for item in content["evidence"]}
    assert cited[candidate["evidence_id"]]["kind"] == "candidate_metadata"
    verified, = [item for item in cited.values() if item["kind"] == "verified_metadata"]
    assert verified["job_key"] == done["key"]
    assert verified["evidence_decision"]["scientific_suitability"] == "unresolved"
    assert len([e for e in cited.values() if e["kind"] == "stream_baseline"]) == 5
    assert all(item["stream"] in review_packet.STREAMS and item["scope"] for item in cited.values())
    assert before == {p.relative_to(root): digest(p) for p in root.rglob("*") if p.is_file()
                      and p.relative_to(root) in before}


def test_packet_identity_ignores_clock_queue_counters_and_repeat_negative_timestamps(tmp_path):
    root = fixture(tmp_path)
    complete(root, acquire(root))
    acquire(root, 124)
    with closing(discovery.connect(root)) as db, db:
        db.execute("INSERT INTO source_events VALUES(1,1,'PCR-001','key','hash','source','rejected_retrieval','missing')")
    before = review_packet.build_packet(root, now=1)
    with closing(discovery.connect(root)) as db, db:
        db.execute("UPDATE sources SET last_checked=999,next_due=1000")
        db.execute("INSERT INTO source_events VALUES(2,999,'PCR-001','key','hash','source','rejected_retrieval','missing')")
        db.execute("INSERT INTO cycles(started,finished,trigger,receipt) VALUES(1,2,'launchd','{}')")
    with closing(ledger.connect(root)) as db, db:
        db.execute("UPDATE jobs SET attempts=99,updated=1000")
    after = review_packet.build_packet(root, now=999)
    assert before["packet_id"] == after["packet_id"]
    assert before["observed_at"] != after["observed_at"]
    assert len(after["content"]["negative_events"]) == 1


@pytest.mark.parametrize("corruption", ["output", "manifest", "input", "provider"])
def test_forged_verified_flag_does_not_survive_custody_checks(tmp_path, corruption):
    root = fixture(tmp_path)
    receipt = complete(root, acquire(root))
    manifest_path = root / "admissions" / (receipt["scientific_key"] + ".json")
    manifest = read(manifest_path)
    output = root / "results" / (receipt["key"] + ".json")
    if corruption == "output":
        forged = read(output)
        forged["source_metadata"]["source_id"] = "GSE999"
        atomic(output, forged)
        # Even a matching output hash plus verified=true cannot forge the input.
        with closing(ledger.connect(root)) as db, db:
            db.execute("UPDATE jobs SET output_hash=?", (digest(output),))
    elif corruption == "manifest":
        manifest["question"] = "Changed without custody update"
        atomic(manifest_path, manifest)
    elif corruption == "input":
        (root / "inputs" / (manifest["inputs"][0]["sha256"] + ".blob")).write_bytes(b"wrong")
    else:
        with closing(discovery.connect(root)) as db, db:
            db.execute("DELETE FROM retrievals")
    packet = review_packet.build_packet(root)
    assert not [e for e in packet["content"]["evidence"] if e["kind"] == "verified_metadata"]
    assert packet["content"]["integrity_exclusions"]


def test_candidates_require_acquired_bytes_matching_provider_and_current_fingerprint(tmp_path):
    root = fixture(tmp_path)
    key = acquire(root)
    assert len(review_packet.build_packet(root)["content"]["candidates"]) == 1
    with closing(discovery.connect(root)) as db, db:
        db.execute("UPDATE sources SET fingerprint=? WHERE key=?", ("f" * 64, key))
    assert review_packet.build_packet(root)["content"]["candidates"] == []
    with closing(discovery.connect(root)) as db, db:
        db.execute("UPDATE sources SET state='investigate' WHERE key=?", (key,))
    assert review_packet.build_packet(root)["content"]["candidates"] == []


def test_candidate_bound_is_fair_and_counts_omitted_exactly(tmp_path):
    root = fixture(tmp_path)
    for number in range(100, 145):
        acquire(root, number)
    for index, stream in enumerate(("PCR-002", "PCR-003", "PCR-004")):
        acquire(root, 200 + index, stream)
    packet = review_packet.build_packet(root)
    candidates = packet["content"]["candidates"]
    assert len(candidates) == 40
    assert {item["stream"] for item in candidates} == set(review_packet.STREAMS[:4])
    assert packet["content"]["counts"]["candidates"] == {"eligible": 48, "selected": 40, "omitted": 8}
    assert len(canonical(packet)) <= review_packet.MAX_PACKET_BYTES


def test_context_is_pinned_evidence_without_dereferencing_document_path(tmp_path):
    root = fixture(tmp_path)
    path = root / "snapshot/review-context.json"
    finding = {"stream": "PCR-004", "summary": "Replicate identity remains unresolved.",
               "source_document": "/a/nonexistent/outside/source.md", "source_sha256": "f" * 64,
               "source_ids": ["FIGSHARE:123.v1"], "classification": "reviewed_project_finding",
               "limitations": ["No outcome values inspected"]}
    atomic(path, {"schema_version": 1, "findings": [finding]})
    with pytest.raises(ValueError, match="not pinned"):
        review_packet.build_packet(root)
    config = read(root / "config.json")
    config["snapshot_sha256"]["review-context.json"] = digest(path)
    atomic(root / "config.json", config)
    packet = review_packet.build_packet(root)
    evidence, = [e for e in packet["content"]["evidence"] if e["kind"] == "project_finding"]
    assert evidence["source_document"] == finding["source_document"]
    atomic(path, {"schema_version": 1, "findings": []})
    with pytest.raises(ValueError, match="checksum"):
        review_packet.build_packet(root)


def test_unknown_or_unpinned_baseline_and_symlinks_fail_closed(tmp_path):
    root = fixture(tmp_path / "runtime")
    baseline = root / "snapshot/discovery-baseline.json"
    baseline.write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum"):
        review_packet.build_packet(root)
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="canonical"):
        review_packet.build_packet(alias)


def test_packet_byte_cap_retains_candidate_evidence_binding_and_exact_counts(tmp_path):
    root = fixture(tmp_path)
    extra = "".join("!Series_supplementary_file = ftp://ftp.ncbi.nlm.nih.gov/geo/series/GSEnnn/GSE123/suppl/" + str(i) + "a" * 110 + ".tsv\n"
                    for i in range(70))
    for number in range(300, 340):
        acquire(root, number, review_packet.STREAMS[number % 4], extra)
    packet = review_packet.build_packet(root)
    assert len(canonical(packet)) <= review_packet.MAX_PACKET_BYTES
    counts = packet["content"]["counts"]["candidates"]
    assert counts["eligible"] == 40 and 0 < counts["selected"] < 40
    assert counts["omitted"] == 40 - counts["selected"]
    evidence = {item["id"] for item in packet["content"]["evidence"]}
    assert all(candidate["evidence_id"] in evidence for candidate in packet["content"]["candidates"])
    assert len([item for item in packet["content"]["evidence"] if item["kind"] == "stream_baseline"]) == 5


def test_pinned_context_cannot_override_evidence_identity(tmp_path):
    root = fixture(tmp_path)
    path = root / "snapshot/review-context.json"
    atomic(path, {"schema_version": 1, "findings": [{
        "stream": "PCR-001", "summary": "Unknown", "source_document": "source.md",
        "source_sha256": "f" * 64, "source_ids": [], "classification": "reviewed_project_finding",
        "limitations": ["Metadata only"], "id": "forged-evidence-id"}]})
    config = read(root / "config.json")
    config["snapshot_sha256"]["review-context.json"] = digest(path)
    atomic(root / "config.json", config)
    with pytest.raises(ValueError, match="invalid pinned project finding"):
        review_packet.build_packet(root)
