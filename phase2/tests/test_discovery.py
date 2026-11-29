from contextlib import closing
import datetime as dt
from hashlib import sha256
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from pdac import admission, discovery, ledger, methods_watch
from test_admission import article, geo, runtime


def setup(tmp_path):
    root = runtime(tmp_path)
    (root / "discovery").mkdir()
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "0")
    return root


def add(db, identifier, stream="PCR-001", kind="europepmc", priority=1):
    with db:
        return discovery.add_source(db, {
            "stream": stream, "kind": kind, "identifier": identifier,
            "question": "Where is the source metadata?", "priority": priority,
            "next_action": "Review source metadata",
        })


def source(db, key):
    return db.execute("SELECT * FROM sources WHERE key=?", (key,)).fetchone()


def page(hits, cursor, *ids):
    return json.dumps({"hitCount": hits, "nextCursorMark": cursor, "resultList": {"result": [
        {"source": source_id, "id": identifier} for source_id, identifier in ids
    ]}}).encode()


def due(db):
    with db:
        db.execute("UPDATE searches SET next_due=0")


def test_identical_semantics_refresh_evidence_without_requeue(tmp_path):
    root = setup(tmp_path)
    with closing(discovery.connect(root)) as db:
        key = add(db, "10.1234/ABCD")
        first = discovery.retrieve_source(root, db, source(db, key), lambda _url: article())
        qualified = discovery.advance(root)["admissions"][0]
        second = discovery.retrieve_source(root, db, source(db, key), lambda _url: article("2027-01-01"))
        assert first["sha256"] != second["sha256"]
        assert first["semantic_sha256"] == second["semantic_sha256"]
        assert not second["changed"]
        assert source(db, key)["blob_sha"] == first["sha256"]
        assert source(db, key)["job_key"] == qualified["key"]
        records = db.execute("SELECT source_id,stream,status,sha256 FROM retrievals ORDER BY id").fetchall()
        assert [tuple(r) for r in records] == [("MED:123", "PCR-001", "ok", r["sha256"]) for r in (first, second)]
    assert discovery.advance(root)["admissions"] == []
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1


@pytest.mark.parametrize(("identifier", "reason"), [
    ("10.1234/wrong", "requested_doi_mismatch"), ("MED:999", "requested_pmid_mismatch"),
    ("PMC999", "requested_pmcid_mismatch"),
])
def test_single_wrong_record_cannot_bind_to_requested_source(tmp_path, identifier, reason):
    root = setup(tmp_path)
    with closing(discovery.connect(root)) as db:
        key = add(db, identifier)
        report = discovery.retrieve_source(root, db, source(db, key), lambda _url: article())
        assert report["status"] == "unavailable" and report["reason"] == reason
        assert source(db, key)["fingerprint"] is None
        rejection = db.execute("SELECT disposition,reason FROM source_events").fetchone()
        assert tuple(rejection) == ("rejected_retrieval", reason)
        assert not db.execute("SELECT 1 FROM retrievals WHERE status='ok'").fetchone()
    assert not list((root / "inputs").iterdir())


def test_cursor_resumes_after_inconsistent_empty_page_and_proves_exhaustion(tmp_path):
    root = setup(tmp_path)
    payloads = iter((page(2, "next", ("MED", "123")), page(2, None), page(2, "next", ("MED", "124"))))
    cursors = []

    def fetch(url):
        discovery.check_url(url)
        query = parse_qs(urlsplit(url).query)
        assert query["sort"] == ["FIRST_IDATE_D desc"]
        assert " AND FIRST_IDATE:[" in query["query"][0]
        cursors.append(query["cursorMark"][0])
        return next(payloads)

    with closing(discovery.connect(root)) as db:
        first = discovery.search(root, db, "PCR-001", fetch)
        due(db)
        empty = discovery.search(root, db, "PCR-001", fetch)
    with closing(discovery.connect(root)) as db:
        due(db)
        last = discovery.search(root, db, "PCR-001", fetch)
        assert [r["membership_count"] for r in db.execute("SELECT membership_count FROM search_pages ORDER BY rowid")] == [1, 1, 2]
        assert db.execute("SELECT count(*) FROM search_members").fetchone()[0] == 2
    assert cursors == ["*", "next", "next"]
    assert first["coverage"] == "partial_backfill_or_window"
    assert empty["coverage"] == "partial_cursor_stalled" and empty["seen_unique_members"] == 1
    assert last["coverage"] == "bounded_window_exhausted"


def test_duplicate_page_membership_does_not_become_complete(tmp_path):
    root = setup(tmp_path)
    with closing(discovery.connect(root)) as db:
        discovery.search(root, db, "PCR-001", lambda _url: page(3, "next", ("MED", "123")))
        due(db)
        duplicate = discovery.search(root, db, "PCR-001", lambda _url: page(3, "next", ("MED", "123"), ("MED", "124")))
        assert duplicate["coverage"] == "partial_index_inconsistent"
        assert db.execute("SELECT cursor FROM searches").fetchone()[0] == "next"
        assert db.execute("SELECT count(*) FROM search_members").fetchone()[0] == 2


def test_fresh_daily_window_advances_while_old_cursors_persist(tmp_path, monkeypatch):
    root = setup(tmp_path)
    clock = SimpleNamespace(date=dt.datetime(2026, 11, 28, 23, 58, tzinfo=dt.timezone.utc))
    monkeypatch.setattr(discovery, "time", SimpleNamespace(time=lambda: clock.date.timestamp()))
    requests = []
    payloads = iter((
        page(2, "daily-28", ("MED", "123")), page(2, "historical", ("MED", "124")),
        page(2, "daily-29", ("MED", "125")), page(2, "historical", ("MED", "126")),
        page(2, "daily-28", ("MED", "127")),
    ))

    def fetch(url):
        query = parse_qs(urlsplit(url).query)
        requests.append((query["query"][0], query["cursorMark"][0]))
        return next(payloads)

    with closing(discovery.connect(root)) as db:
        first = discovery.search(root, db, "PCR-001", fetch)
        history = discovery.search(root, db, "PCR-001", fetch, lane="backfill")
        clock.date += dt.timedelta(minutes=5)
        fresh = discovery.search(root, db, "PCR-001", fetch)
        continuation = discovery.search(root, db, "PCR-001", fetch, lane="backfill")
        assert first["cutoff"] == "2026-11-28" and fresh["cutoff"] == "2026-11-29"
        assert history["window_key"] == continuation["window_key"]
        assert requests[2][1] == "*" and requests[3][1] == "historical"
        assert requests[1][0] == requests[3][0]
        pending = db.execute("SELECT cursor FROM search_windows WHERE key=?", (first["window_key"],)).fetchone()
        assert pending["cursor"] == "daily-28"
        assert continuation["coverage"] == "bounded_window_exhausted"
        clock.date += dt.timedelta(days=1)
        oldest = discovery.search(root, db, "PCR-001", fetch, lane="backfill")
        assert oldest["window_key"] == first["window_key"] and requests[-1][1] == "daily-28"
        assert oldest["coverage"] == "bounded_window_exhausted"


def test_rejected_admission_does_not_prevent_another_stream_from_advancing(tmp_path, monkeypatch):
    root = setup(tmp_path)
    original = admission.admit_assignment

    def check(root, assignment):
        if assignment["stream"] == "PCR-002":
            raise ValueError("fixture rejection")
        return original(root, assignment)

    monkeypatch.setattr(admission, "admit_assignment", check)
    with closing(discovery.connect(root)) as db:
        blocked = add(db, "GSE123", "PCR-002", "geo")
        accepted = add(db, "GSE123", "PCR-003", "geo", priority=2)
        report = discovery.advance(root, lambda _url: geo())
        assert len(report["admissions"]) == 2
        assert source(db, blocked)["state"] == "blocked"
        assert source(db, accepted)["state"] == "admitted"
        assert db.execute("SELECT disposition FROM source_events").fetchone()[0] == "admission_rejected"


def test_two_failed_acquisitions_leave_other_leads_due(tmp_path):
    root = setup(tmp_path)
    calls = []

    def fail(url):
        calls.append(url)
        raise OSError("fixture unavailable")

    with closing(discovery.connect(root)) as db:
        for identifier in ("GSE123", "GSE124", "GSE125"):
            add(db, identifier, kind="geo")
        report = discovery.advance(root, fail)
        assert report["retrieval_attempts"] == len(calls) == 2
        assert report["status"] == "bounded_deferred"
        assert db.execute("SELECT count(*) FROM sources WHERE last_checked IS NULL").fetchone()[0] == 1


def test_typed_links_only_create_metadata_leads(tmp_path):
    root = setup(tmp_path)
    calls = []
    payload = json.loads(article())
    record = payload["resultList"]["result"][0]
    record["fullTextUrlList"] = {"fullTextUrl": [{"url": "https://www.ebi.ac.uk/measurements.xlsx"}]}
    record["dbCrossReferenceList"] = {"dbCrossReference": [
        {"dbName": "GEO", "dbCrossReferenceInfo": [{"info1": "GSE124"}, {"info1": "GSE125/measurements.xlsx"}]},
        {"dbName": "OTHER", "dbCrossReferenceInfo": [{"info1": "GSE456"}]},
    ]}

    def fetch(url):
        discovery.check_url(url)
        calls.append(url)
        return json.dumps(payload).encode()

    with closing(discovery.connect(root)) as db:
        key = add(db, "MED:123")
        report = discovery.retrieve_source(root, db, source(db, key), fetch)
        assert report["linked_leads"] == 1
        key = add(db, "GSE123", kind="geo")
        report = discovery.retrieve_source(root, db, source(db, key), lambda _url: geo("!Series_pubmed_id = 125\n"))
        assert report["linked_leads"] == 1
        relations = dict(db.execute("SELECT subject,response_sha FROM source_events WHERE disposition='linked_metadata_lead'"))
        assert relations == {"GSE124": sha256(json.dumps(payload).encode()).hexdigest(), "MED:125": report["sha256"]}
    assert len(calls) == 1
    for url in ("https://www.ebi.ac.uk/measurements.xlsx", "https://ndownloader.figshare.com/files/456"):
        with pytest.raises(ValueError):
            discovery.check_url(url)
    with pytest.raises(ValueError, match="metadata_redirect_refused"):
        discovery.SafeRedirect().redirect_request(None, None, 302, "", {}, calls[0])


def test_daily_methods_watch_has_separate_coverage_and_no_forced_repeat(tmp_path, monkeypatch):
    root = setup(tmp_path)
    watched = []

    def watch(watch_root):
        watched.append(watch_root)
        return {"status": "unavailable", "reason": "fixture_index_unavailable", "attachment_bodies_downloaded": 0}

    monkeypatch.setattr(methods_watch, "scan", watch)
    first = discovery.discover(root, fetcher=lambda url: page(1, "next", ("MED", "123")))
    second = discovery.discover(root, force=True, fetcher=lambda url: page(0, None))
    assert watched == [root]
    assert first["status"] == "partial"
    assert first["methods_watch"]["reason"] == "fixture_index_unavailable"
    assert first["unavailable"] == {"sources": 0, "searches": 0, "methods_watch": 1}
    assert second["methods_watch"]["status"] == "not_due"
