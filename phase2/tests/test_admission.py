from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3

import pytest

from pdac import admission, ledger, qualification
from pdac.common import atomic, digest, read

PHASE2 = Path(__file__).resolve().parents[1]


def test_completed_scientific_identity_cannot_repeat_after_migration(tmp_path):
    root = runtime(tmp_path)
    assignment = staged(root, geo())
    identity = admission.prepare(root, assignment)["scientific_key"]
    atomic(root / "predecessor.json", {"jobs": [{"scientific_key": identity, "state": "verified"}]})
    config = read(root / "config.json")
    config["predecessor_sha256"] = digest(root / "predecessor.json")
    atomic(root / "config.json", config)
    assignment["question"] = "A different wording does not change this inherited result"
    with pytest.raises(admission.AlreadyCompletedControl):
        admission.admit_assignment(root, assignment)
    db = ledger.connect(root)
    assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
    db.close()


def runtime(tmp_path, mode="fixture"):
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir(parents=True)
    (tmp_path / "inputs").mkdir()
    shutil.copyfile(PHASE2 / "protocols.json", snapshot / "protocols.json")
    shutil.copyfile(PHASE2.parent / "research/phase2/pcr005-protocol.md", snapshot / "pcr005-protocol.md")
    shutil.copytree(PHASE2 / "fixtures", snapshot / "fixtures")
    atomic(tmp_path / "config.json", {
        "mode": mode, "snapshot_sha256": {"protocols.json": digest(snapshot / "protocols.json")},
    })
    return tmp_path


def staged(root, raw, source_id="GSE123", format_name="geo_soft", stream="PCR-001"):
    checksum = sha256(raw).hexdigest()
    (root / "inputs" / (checksum + ".blob")).write_bytes(raw)
    return {
        "schema_version": 1, "assignment_type": "source_qualification",
        "protocol_version": "source-qualification-v1",
        "question_id": f"source-qualification-v1:{stream}:{source_id}",
        "question": "Which metadata are available?", "stream": stream, "inputs": [{
            "role": "primary", "source_id": source_id, "format": format_name,
            "sha256": checksum, "size_bytes": len(raw),
        }],
    }


def geo(extra=""):
    return (
        "^SERIES = GSE123\n!Series_geo_accession = GSE123\n"
        "!Series_status = Public on Feb 12 2025\n"
        "!Series_last_update_date = Feb 13 2025\n"
        "!Series_supplementary_file = ftp://ftp.ncbi.nlm.nih.gov/geo/series/GSEnnn/GSE123/suppl/counts.tsv.gz\n"
        "!Series_overall_design = MASKED_TEST_SENTINEL: 9.06172\n"
        + extra
    ).encode()


def article(indexed_at="2026-01-01"):
    return json.dumps({
        "version": "9", "hitCount": 1, "resultList": {"result": [{
            "source": "MED", "id": "123", "pmid": "123", "pmcid": "PMC123",
            "doi": "10.1234/abcd", "hasSuppl": "Y", "isOpenAccess": "N",
            "abstractText": "MASKED_TEST_SENTINEL", "firstIndexDate": indexed_at,
        }]},
    }).encode()


def figshare(name="supplement.xlsx"):
    return json.dumps({
        "id": 123, "version": 1, "doi": "10.1234/deposit", "resource_doi": "10.1234/paper",
        "is_public": True, "is_confidential": False, "description": "MASKED_TEST_SENTINEL",
        "license": {"value": 52, "name": "CC BY", "url": "https://creativecommons.org/licenses/by/4.0/"},
        "files": [{
            "id": 456, "name": name, "size": 999, "is_link_only": False,
            "download_url": "https://ndownloader.figshare.com/files/456",
            "supplied_md5": "1" * 32, "computed_md5": "1" * 32,
        }],
    }).encode()


def load(root, receipt):
    with ledger.connect(root) as db:
        row = db.execute("SELECT spec FROM jobs WHERE key=?", (receipt["key"],)).fetchone()
    return admission.load_assignment(root, dict(json.loads(row["spec"]), key=receipt["key"]))


def test_geo_metadata_verified_without_masked_narrative_or_rights(tmp_path):
    root = runtime(tmp_path)
    assignment = staged(root, geo())
    receipt = admission.admit_assignment(root, assignment)
    manifest = load(root, receipt)
    result = qualification.execute_qualification(root, manifest)
    assert receipt["state"] == "queued"
    assert manifest["priority_inputs"]["priority"] == 1
    assert manifest["inputs"][0]["evidence_admissibility"] == "invented_software_control"
    assert "provider_retrieval" not in manifest["inputs"][0]
    assert result["verified"] is True
    assert result["kind"] == "fixture"
    assert result["source_metadata"]["inventory"]["supplement_filenames_listed"] == ["counts.tsv.gz"]
    assert result["evidence_decision"]["linked_file_rights"] == "unresolved"
    assert "MASKED_TEST_SENTINEL" not in json.dumps((result, manifest))


def test_rephrasing_retrieval_fields_and_order_do_not_reseed_ledger(tmp_path):
    root = runtime(tmp_path)
    assignment = staged(root, article(), "MED:123", "europepmc_core", "PCR-004")
    first = admission.admit_assignment(root, assignment)
    with ledger.connect(root) as db:
        ledger.finish(db, first["key"], "verified", output_hash="1" * 64)
    repeated = staged(root, article("2027-02-28"), "MED:123", "europepmc_core", "PCR-004")
    repeated["question"] = "What can the updated search reply establish?"
    second = admission.admit_assignment(root, repeated)
    assert second == dict(first, enqueued=False, state="verified")
    manifest = load(root, second)
    assert manifest["question"] == assignment["question"]
    assert manifest["inputs"][0]["sha256"] == assignment["inputs"][0]["sha256"]
    result = qualification.execute_qualification(root, manifest)
    assert result["source_metadata"]["declared_open_access"] == "no"
    assert result["source_metadata"]["article_rights"] == "unresolved"


def test_geo_date_only_update_keeps_first_job_and_provenance(tmp_path):
    root = runtime(tmp_path)
    original = staged(root, geo())
    first = admission.admit_assignment(root, original)
    updated = staged(root, geo().replace(b"Feb 13 2025", b"Mar 5 2026"))
    assert updated["inputs"][0]["sha256"] != original["inputs"][0]["sha256"]
    second = admission.admit_assignment(root, updated)
    assert second == dict(first, enqueued=False)
    with ledger.connect(root) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1
    manifest = load(root, second)
    result = qualification.execute_qualification(root, manifest)
    assert result["source_payload_sha256"] == original["inputs"][0]["sha256"]
    assert result["source_metadata"]["declared_series_last_update"] == "Feb 13 2025"


def test_new_versioned_deposit_inventory_retains_rights_boundary(tmp_path):
    root = runtime(tmp_path)
    assignment = staged(root, figshare(), "FIGSHARE:123.v1", "figshare_article", "PCR-003")
    receipt = admission.admit_assignment(root, assignment)
    result = qualification.execute_qualification(root, load(root, receipt))
    inventory, = result["source_metadata"]["inventory"]["files_listed"]
    assert result["source_metadata"]["deposit_license"] == "cc-by-4.0"
    assert inventory["md5_declarations"] == "provider_fields_agree"
    assert result["evidence_decision"]["linked_file_access"] == "unresolved"
    assert "download_url" not in inventory and "MASKED_TEST_SENTINEL" not in json.dumps(result)
    changed = staged(root, figshare("new-inventory.xlsx"), "FIGSHARE:123.v1", "figshare_article", "PCR-003")
    assert admission.admit_assignment(root, changed)["key"] != receipt["key"]


@pytest.mark.parametrize("change", ["mode", "command", "format", "count_boolean", "question_id", "checksum"])
def test_rejects_untrusted_controls_and_unregistered_or_corrupt_inputs(tmp_path, change):
    root = runtime(tmp_path)
    assignment = staged(root, geo())
    entry = assignment["inputs"][0]
    if change == "mode":
        assignment["mode"] = "real"
    elif change == "command":
        assignment["command"] = "python arbitrary.py"
    elif change == "format":
        entry["format"] = "held_out_table"
    elif change == "count_boolean":
        entry["size_bytes"] = True
    elif change == "question_id":
        assignment["question_id"] = "looks-new-but-same-source"
    else:
        (root / "inputs" / (entry["sha256"] + ".blob")).write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        admission.admit_assignment(root, assignment)
    assert not list((root / "admissions").glob("*.json"))


def test_rejects_measurement_record_and_wrong_source(tmp_path):
    root = runtime(tmp_path)
    for raw in (geo("^SAMPLE = GSM1\n"), geo("ID_REF\tVALUE\nprobe\t99\n"),
                geo().replace(b"GSE123", b"GSE999")):
        with pytest.raises(ValueError):
            admission.admit_assignment(root, staged(root, raw))


def test_recovery_finishes_only_valid_unqueued_locked_admissions(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    assignment = staged(root, geo())

    def stopped_after_lock(*_args, **_kwargs):
        raise InterruptedError("injected stop after durable admission")

    with monkeypatch.context() as injected:
        injected.setattr(ledger, "add", stopped_after_lock)
        with pytest.raises(InterruptedError):
            admission.admit_assignment(root, assignment)
    lock, = (root / "admissions").glob("*.json")
    assert read(lock)["scientific_key"] == lock.stem
    (root / "admissions" / ("9" * 64 + ".json")).write_text("{invalid")
    recovery = admission.recover_admissions(root)
    recovered, = recovery["recovered"]
    assert recovery["blocked_locks"] == ["9" * 64 + ".json"]
    assert recovered["enqueued"] is True
    assert admission.admit_assignment(root, assignment)["key"] == recovered["key"]
    assert admission.recover_admissions(root)["recovered"] == []


def test_lock_and_independent_reader_mismatch_cannot_verify(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    receipt = admission.admit_assignment(root, staged(root, geo()))
    manifest = load(root, receipt)
    with monkeypatch.context() as injected:
        original = qualification.geo_independent

        def altered(content):
            fields = original(content)
            fields["!Series_overall_design"] = []
            return fields

        injected.setattr(qualification, "geo_independent", altered)
        with pytest.raises(qualification.IndependentMetadataMismatch):
            qualification.execute_qualification(root, manifest)
    lock = root / "admissions" / (receipt["scientific_key"] + ".json")
    tampered = deepcopy(manifest)
    tampered["priority_inputs"]["priority"] = 0
    atomic(lock, tampered)
    with pytest.raises(ValueError, match="locked assignment integrity"):
        load(root, receipt)
    with ledger.connect(root) as db:
        assert db.execute("SELECT state FROM jobs").fetchone()[0] == "queued"


def test_published_control_fixtures_use_same_lock_and_real_history_prevents_replay(tmp_path):
    fixture = runtime(tmp_path / "fixture")
    catalog = read(fixture / "snapshot/protocols.json")
    protocol = catalog["protocols"]["pcr005-archived-v1"]
    question_id = "pcr005-lockeddesign-paired-success"
    source, = protocol["questions"][question_id]["inputs"]
    assignment = {
        "schema_version": 1, "assignment_type": "published_control_replication",
        "protocol_version": "pcr005-archived-v1", "question_id": question_id,
        "question": "Can the published paired benchmark be reproduced?", "stream": "PCR-005",
        "inputs": [{**{key: source[key] for key in ("role", "source_id", "format")},
                    **{key: source["fixture"][key] for key in ("sha256", "size_bytes")}}],
    }
    receipt = admission.admit_assignment(fixture, assignment)
    manifest = load(fixture, receipt)
    assert manifest["action"] == "rna"
    assert manifest["analysis_plan"]["uncertainty"]["bootstrap_reps"] == 2000
    assert manifest["inputs"][0]["sha256"] == digest(fixture / "snapshot/fixtures/rna.csv")

    live = runtime(tmp_path / "live", mode="real")
    atomic(live / "predecessor.json", {"jobs": [{
        "stream": "PCR-005", "action": "rna", "state": "verified", "attempts": 1,
        "input_sha256": source["sha256"], "output_hash": "1" * 64,
    }]})
    with pytest.raises(ValueError, match="exact pinned input"):
        admission.admit_assignment(live, assignment)
    assignment["inputs"][0].update(sha256=source["sha256"], size_bytes=source["size_bytes"])
    with pytest.raises(ValueError, match="predecessor history checksum mismatch"):
        admission.admit_assignment(live, assignment)
    config = read(live / "config.json")
    config["predecessor_sha256"] = digest(live / "predecessor.json")
    atomic(live / "config.json", config)
    with pytest.raises(admission.AlreadyCompletedControl):
        admission.admit_assignment(live, assignment)
    assert not list((live / "admissions").glob("*.json"))


GEO_URL = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE123&targ=self&form=text&view=brief"


def retrieval(root, assignment, *, stream=None, url=GEO_URL, status="ok"):
    entry, = assignment["inputs"]
    with sqlite3.connect(root / "programme.sqlite3") as db:
        db.execute("""CREATE TABLE IF NOT EXISTS retrievals
            (id INTEGER PRIMARY KEY, stream TEXT, source_id TEXT, sha256 TEXT,
             bytes INTEGER, url TEXT, status TEXT)""")
        db.execute("INSERT INTO retrievals(stream,source_id,sha256,bytes,url,status) VALUES (?,?,?,?,?,?)",
                   (stream or assignment["stream"], entry["source_id"], entry["sha256"],
                    entry["size_bytes"], url, status))


def test_real_admission_requires_matching_successful_source_retrieval(tmp_path):
    root = runtime(tmp_path, mode="real")
    assignment = staged(root, geo())
    with pytest.raises(ValueError, match="provider retrieval ledger required"):
        admission.admit_assignment(root, assignment)
    retrieval(root, assignment, stream="PCR-002")
    retrieval(root, assignment, url=GEO_URL.replace("GSE123", "GSE999"))
    retrieval(root, assignment, url=GEO_URL.replace("www.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov.example.com"))
    retrieval(root, assignment, status="unavailable")
    with pytest.raises(ValueError, match="matching successful provider retrieval required"):
        admission.admit_assignment(root, assignment)
    assert not list((root / "admissions").glob("*.json"))

    retrieval(root, assignment)
    receipt = admission.admit_assignment(root, assignment)
    manifest = load(root, receipt)
    entry, = manifest["inputs"]
    assert entry["evidence_admissibility"] == "public_source_metadata_only"
    assert entry["provider_retrieval"] == {"url": GEO_URL, "sha256": entry["sha256"]}
    # A byte-identical, admissible second receipt cannot modify the first lock.
    retrieval(root, assignment, url=GEO_URL.replace("acc=GSE123&targ=self", "targ=self&acc=GSE123"))
    assert admission.admit_assignment(root, assignment)["key"] == receipt["key"]
    assert load(root, receipt) == manifest


def test_real_europe_pmc_query_must_match_article_identifiers(tmp_path):
    root = runtime(tmp_path, mode="real")
    assignment = staged(root, article(), "MED:123", "europepmc_core", "PCR-004")
    endpoint = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    suffix = "&format=json&resultType=core&pageSize=1"
    retrieval(root, assignment, url=endpoint + "?query=DOI%3A10.1234%2Fother" + suffix)
    with pytest.raises(ValueError, match="matching successful provider retrieval required"):
        admission.admit_assignment(root, assignment)
    retrieval(root, assignment, url=endpoint + "?query=DOI%3A10.1234%2Fabcd" + suffix)
    assert admission.admit_assignment(root, assignment)["enqueued"] is True


def test_real_figshare_retrieval_must_name_exact_version(tmp_path):
    root = runtime(tmp_path, mode="real")
    assignment = staged(root, figshare(), "FIGSHARE:123.v1", "figshare_article", "PCR-003")
    endpoint = "https://api.figshare.com/v2/articles/123"
    retrieval(root, assignment, url=endpoint)
    retrieval(root, assignment, url=endpoint + "/versions/2")
    with pytest.raises(ValueError, match="matching successful provider retrieval required"):
        admission.admit_assignment(root, assignment)
    retrieval(root, assignment, url=endpoint + "/versions/1")
    assert admission.admit_assignment(root, assignment)["enqueued"] is True
