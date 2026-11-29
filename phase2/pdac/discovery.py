"""Bounded public metadata discovery. No measurement URLs are downloaded.

Modified for the standing mandate, 2026-11-29. Source text is data only.
"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
import urllib.parse
import urllib.request

from .common import atomic, digest, key_for, read

DAY = 86400
LIMIT = 2_000_000
HOSTS = {"www.ebi.ac.uk", "www.ncbi.nlm.nih.gov", "api.figshare.com"}
EPMC_INDEX_SORT = "FIRST_IDATE_D desc"
GSE = re.compile(r"GSE[1-9][0-9]{2,8}")
MED = re.compile(r"MED:[1-9][0-9]{0,8}")
PMC = re.compile(r"(?:(?:PMC|PMCID):)?(PMC[1-9][0-9]{0,8})")
DOI = re.compile(r"10\.[0-9]{4,9}/[-._;()/:A-Za-z0-9]{1,120}")
QUERIES = {
    "PCR-001": '(pancreatic AND organoid AND (pharmacotyping OR "drug response" OR transcriptome))',
    "PCR-002": '(pancreatic AND (organoid OR "cell line") AND (CRISPR OR dependency OR CDS2))',
    "PCR-003": '(pancreatic AND adagrasib AND (resistance OR progression))',
    "PCR-004": '(pancreatic AND organoid AND (combination OR synergy))',
    "PCR-005": '("LockedDesign" AND RNA)',
}


def connect(root):
    db = sqlite3.connect(Path(root) / "programme.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS streams(
        id TEXT PRIMARY KEY,question TEXT,priority INTEGER,blocker TEXT,next_action TEXT);
      CREATE TABLE IF NOT EXISTS sources(
        key TEXT PRIMARY KEY,stream TEXT,kind TEXT,identifier TEXT,source_id TEXT,
        question TEXT,priority INTEGER,state TEXT,blocker TEXT,next_action TEXT,
        fingerprint TEXT,blob_sha TEXT,format TEXT,bytes INTEGER,
        last_checked REAL,next_due REAL,job_key TEXT);
      CREATE TABLE IF NOT EXISTS retrievals(
        id INTEGER PRIMARY KEY,source_key TEXT,url TEXT,observed REAL,sha256 TEXT,
        bytes INTEGER,status TEXT,reason TEXT,semantic_hash TEXT,source_id TEXT,stream TEXT);
      CREATE TABLE IF NOT EXISTS searches(
        key TEXT PRIMARY KEY,stream TEXT,query TEXT,cursor TEXT,cutoff TEXT,
        window_start TEXT,next_due REAL,last_success REAL,coverage TEXT,hits INTEGER,lane TEXT);
      CREATE TABLE IF NOT EXISTS search_windows(
        key TEXT PRIMARY KEY,stream TEXT,origin TEXT,query TEXT,cursor TEXT,
        cutoff TEXT,window_start TEXT,last_success REAL,coverage TEXT,hits INTEGER);
      CREATE INDEX IF NOT EXISTS search_window_pending ON search_windows(stream,cutoff)
        WHERE cursor IS NOT NULL;
      CREATE TABLE IF NOT EXISTS search_pages(
        window_key TEXT, request_cursor TEXT, response_sha TEXT, next_cursor TEXT,
        observed_hits INTEGER, expected_hits INTEGER, membership_count INTEGER, coverage TEXT,
        PRIMARY KEY(window_key,request_cursor,response_sha));
      CREATE TABLE IF NOT EXISTS search_members(
        window_key TEXT, member_id TEXT, first_cursor TEXT,
        PRIMARY KEY(window_key,member_id));
      CREATE TABLE IF NOT EXISTS source_events(
        id INTEGER PRIMARY KEY, observed REAL,stream TEXT,source_key TEXT,response_sha TEXT,
        subject TEXT,disposition TEXT,reason TEXT);
      CREATE TABLE IF NOT EXISTS decisions(
        key TEXT PRIMARY KEY,stream TEXT,question TEXT,priority INTEGER,
        blocker TEXT,next_action TEXT,evidence TEXT,state TEXT);
      CREATE TABLE IF NOT EXISTS cycles(
        id INTEGER PRIMARY KEY,started REAL,finished REAL,trigger TEXT,receipt TEXT);
      CREATE TABLE IF NOT EXISTS faults(
        id INTEGER PRIMARY KEY,observed REAL,component TEXT,reason TEXT);
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
    """)
    with db:
        columns = {row["name"] for row in db.execute("PRAGMA table_info(retrievals)")}
        for name in ("source_id", "stream"):
            if name not in columns:
                db.execute(f"ALTER TABLE retrievals ADD COLUMN {name} TEXT")
        search_columns = {row["name"] for row in db.execute("PRAGMA table_info(searches)")}
        if "lane" not in search_columns:
            db.execute("ALTER TABLE searches ADD COLUMN lane TEXT")
        for row in db.execute("SELECT * FROM searches WHERE lane IS NULL").fetchall():
            origin = "backfill" if row["window_start"] == "2010-01-01" else "recent"
            db.execute("INSERT OR IGNORE INTO search_windows VALUES(?,?,?,?,?,?,?,?,?,?)", (
                key_for([row["stream"], row["query"]]), row["stream"], origin, row["query"], row["cursor"],
                row["cutoff"], row["window_start"], row["last_success"], row["coverage"], row["hits"],
            ))
            db.execute("UPDATE searches SET key=?,lane=? WHERE key=?", (row["stream"] + ":" + origin, origin, row["key"]))
    return db


def setting(db, key, value=None):
    if value is not None:
        with db:
            db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def seed(root):
    db = connect(root)
    baseline = read(Path(root) / "snapshot/discovery-baseline.json")
    with db:
        for row in baseline["streams"]:
            db.execute("INSERT OR IGNORE INTO streams VALUES(?,?,?,?,?)", tuple(row[k] for k in ("id", "question", "priority", "blocker", "next_action")))
        for row in baseline["sources"]:
            add_source(db, row)
        for stream, question, action in [
            ("PCR-001", "Change 130-gene method or substitute processing pipeline?", "Owner reviews a separate protocol only if proposed; existing 130-gene search continues"),
            ("PCR-003", "Approve a new original or held-out test?", "Require exact locked endpoint, independent cohort, assay evaluability and adequate precision before review"),
            ("PCR-004", "Change the fixed-anchor method?", "Require recovered published expected-response function first; any alternative model is a new decision"),
        ]:
            db.execute("INSERT OR IGNORE INTO decisions VALUES(?,?,?,?,?,?,?,?)", (key_for([stream, question]), stream, question, 20, "reserved_scope", action, "standing-mandate-v1", "conditional_not_requested"))
    db.close()


def add_source(db, row):
    ident = str(row["identifier"])
    if row["kind"] == "europepmc":
        ident = ident.lower() if DOI.fullmatch(ident) else ident
        match = PMC.fullmatch(ident)
        if match:
            ident = "PMCID:" + match[1]
    k = key_for([row["stream"], row["kind"], ident])
    db.execute("""INSERT OR IGNORE INTO sources(key,stream,kind,identifier,source_id,question,priority,state,blocker,next_action,next_due)
                  VALUES(?,?,?,?,?,?,?,'investigate',NULL,?,0)""", (k, row["stream"], row["kind"], ident, row.get("source_id", ident), row["question"], row.get("priority", 10), row["next_action"]))
    return k


def source_event(db, stream, source_key, sha, subject, disposition, reason):
    db.execute("""INSERT INTO source_events(observed,stream,source_key,response_sha,subject,disposition,reason)
                  VALUES(?,?,?,?,?,?,?)""", (time.time(), stream, source_key, sha, subject, disposition, reason))


def linked_sources(db, row, semantic, data, paper, sha):
    """Translate only explicit provider relation fields to supported metadata IDs."""
    candidates = set()
    if row["kind"] == "geo":
        for pmid in semantic["identifiers"]["pubmed_ids"]:
            candidates.add(("europepmc", "MED:" + pmid, "geo_pubmed_relation"))
        for line in data.decode().splitlines():
            match = re.fullmatch(r"!Series_relation = GEO: (GSE[1-9][0-9]{2,8})", line)
            if match:
                candidates.add(("geo", match[1], "geo_series_relation"))
    elif row["kind"] == "europepmc":
        cross_refs = paper.get("dbCrossReferenceList")
        records = cross_refs.get("dbCrossReference") if type(cross_refs) is dict else None
        if type(records) is list:
            for relation in records[:40]:
                if type(relation) is not dict or relation.get("dbName") != "GEO":
                    continue
                entries = relation.get("dbCrossReferenceInfo")
                entries = entries if type(entries) is list else [entries]
                for entry in entries[:20]:
                    accession = entry.get("info1") if type(entry) is dict else None
                    if type(accession) is str and GSE.fullmatch(accession):
                        candidates.add(("geo", accession, "europepmc_geo_cross_reference"))
    else:
        paper_doi = semantic["identifiers"]["related_article_doi"]
        if paper_doi and DOI.fullmatch(paper_doi):
            candidates.add(("europepmc", paper_doi, "figshare_related_article"))
    linked = 0
    for kind, ident, relation in sorted(candidates)[:4]:
        existing = db.execute("SELECT 1 FROM sources WHERE stream=? AND kind=? AND (identifier=? OR source_id=?)",
                              (row["stream"], kind, ident, ident)).fetchone()
        if existing:
            continue
        add_source(db, {"stream": row["stream"], "kind": kind, "identifier": ident,
                        "question": "Does this explicitly linked source resolve the registered metadata gap?",
                        "priority": 25, "next_action": "Qualify the linked record's public metadata only"})
        source_event(db, row["stream"], row["key"], sha, ident, "linked_metadata_lead", relation)
        linked += 1
    if len(candidates) > 4:
        source_event(db, row["stream"], row["key"], sha, None, "deferred", "typed_link_fanout_limit")
    return linked


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("metadata_redirect_refused")


def check_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username or parsed.password or parsed.port or parsed.fragment:
        raise ValueError("unapproved_public_endpoint")
    items = urllib.parse.parse_qsl(parsed.query, strict_parsing=True, max_num_fields=6)
    query = dict(items)
    if len(items) != len(query):
        raise ValueError("metadata_path_not_allowlisted")
    if parsed.hostname == "www.ncbi.nlm.nih.gov" and parsed.path == "/geo/query/acc.cgi":
        accession = query.get("acc", "")
        if GSE.fullmatch(accession) and query == {"acc": accession, "targ": "self", "form": "text", "view": "brief"}:
            return
    elif parsed.hostname == "www.ebi.ac.uk" and parsed.path == "/europepmc/webservices/rest/search":
        lookup = {"query", "format", "resultType", "pageSize"}
        scan = lookup | {"cursorMark", "sort"}
        if (query.get("format") == "json" and query.get("query") and
                ((set(query) == lookup and query["resultType"] == "core" and query["pageSize"] == "1") or
                 (set(query) == scan and query["resultType"] == "idlist" and query["pageSize"] == "10"
                  and query["sort"] == EPMC_INDEX_SORT))):
            return
    elif (parsed.hostname == "api.figshare.com" and not query
          and re.fullmatch(r"/v2/articles/[0-9]+(?:/versions/[0-9]+)?", parsed.path)):
        return
    raise ValueError("metadata_path_not_allowlisted")


def fetch(url):
    check_url(url)
    # Sequential calls, at most one per second, below the NCBI anonymous limit.
    time.sleep(1)
    request = urllib.request.Request(url, headers={"User-Agent": "PDAC-public-metadata/1.0 (local noncommercial research)", "Accept": "application/json,text/plain,application/xml"})
    with urllib.request.build_opener(SafeRedirect).open(request, timeout=15) as response:
        check_url(response.url)
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("metadata_size_limit")
        if response.status != 200:
            raise ValueError("metadata_http_status")
        return data


def blob(root, data):
    sha = hashlib.sha256(data).hexdigest()
    path = Path(root) / "inputs" / (sha + ".blob")
    if path.exists():
        if digest(path) != sha:
            raise ValueError("cached_blob_corrupt")
        return sha
    fd, temp = tempfile.mkstemp(prefix=".download-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data); out.flush(); os.fsync(out.fileno())
        os.replace(temp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if os.path.exists(temp): os.unlink(temp)
    return sha


def url_for(row):
    kind, ident = row["kind"], str(row["identifier"])
    if kind == "geo" and GSE.fullmatch(ident):
        return "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?" + urllib.parse.urlencode({"acc": ident, "targ": "self", "form": "text", "view": "brief"})
    if kind == "figshare" and re.fullmatch(r"[0-9]{1,12}", ident):
        return "https://api.figshare.com/v2/articles/" + ident
    query = None
    if kind == "europepmc":
        if MED.fullmatch(ident):
            query = "EXT_ID:" + ident[4:] + " AND SRC:MED"
        elif match := PMC.fullmatch(ident):
            query = "PMCID:" + match[1]
        elif DOI.fullmatch(ident):
            query = "DOI:" + ident
    if query is not None:
        return "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": 1})
    raise ValueError("unapproved_source_identity")


def retrieve_source(root, db, row, fetcher=fetch):
    from .qualification import semantic_metadata, unique_object
    now = time.time()
    url = source_id = data = paper = None
    try:
        url = url_for(row)
        data = fetcher(url)
        fmt = {"geo": "geo_soft", "europepmc": "europepmc_core", "figshare": "figshare_article"}[row["kind"]]
        if fmt == "figshare_article":
            obj = json.loads(data, object_pairs_hook=unique_object)
            version = obj.get("version")
            if (type(version) is not int or not 1 <= version <= 10000 or
                    type(obj.get("id")) is not int or str(obj["id"]) != row["identifier"]):
                raise ValueError("figshare_identity")
            # Pin the actual version, rather than treating the mutable landing record as input.
            url += "/versions/" + str(version)
            data = fetcher(url)
            source_id = "FIGSHARE:" + row["identifier"] + ".v" + str(version)
        elif fmt == "geo_soft":
            source_id = row["identifier"]
        else:
            obj = json.loads(data, object_pairs_hook=unique_object)
            records = obj["resultList"]["result"]
            if type(obj.get("hitCount")) is not int or obj["hitCount"] != 1 or len(records) != 1:
                raise ValueError("article_identity_ambiguous")
            paper = records[0]
            source_id = paper["source"] + ":" + paper["id"]
            expected = row["identifier"]
            doi = paper.get("doi")
            if DOI.fullmatch(expected) and (type(doi) is not str or doi.lower() != expected.lower()):
                raise ValueError("requested_doi_mismatch")
            if MED.fullmatch(expected) and source_id != expected:
                raise ValueError("requested_pmid_mismatch")
            if (match := PMC.fullmatch(expected)) and paper.get("pmcid") != match[1]:
                raise ValueError("requested_pmcid_mismatch")
        semantic = semantic_metadata(data, fmt, source_id)
        fingerprint, sha = key_for(semantic), blob(root, data)
        changed = row["fingerprint"] != fingerprint
        with db:
            db.execute("""INSERT INTO retrievals(source_key,url,observed,sha256,bytes,status,semantic_hash,source_id,stream)
                          VALUES(?,?,?,?,?,'ok',?,?,?)""",
                       (row["key"], url, now, sha, len(data), fingerprint, source_id, row["stream"]))
            db.execute("""UPDATE sources SET source_id=?,fingerprint=?,blob_sha=CASE WHEN ? THEN ? ELSE blob_sha END,
                          format=?,bytes=CASE WHEN ? THEN ? ELSE bytes END,last_checked=?,next_due=?,
                          state=CASE WHEN ? THEN 'qualify' ELSE state END,blocker=CASE WHEN ? THEN NULL ELSE blocker END,
                          job_key=CASE WHEN ? THEN NULL ELSE job_key END WHERE key=?""", (source_id, fingerprint, changed, sha, fmt, changed, len(data), now, now + DAY, changed, changed, changed, row["key"]))
            linked = linked_sources(db, row, semantic, data, paper, sha)
        return {"source_key": row["key"], "source_id": source_id, "changed": changed, "sha256": sha,
                "semantic_sha256": fingerprint, "linked_leads": linked}
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        reason = str(error) if str(error) in {
            "requested_doi_mismatch", "requested_pmid_mismatch", "requested_pmcid_mismatch",
            "article_identity_ambiguous", "figshare_identity", "metadata_redirect_refused",
            "unapproved_source_identity", "metadata_path_not_allowlisted",
        } else type(error).__name__
        checksum = hashlib.sha256(data).hexdigest() if type(data) is bytes else None
        with db:
            db.execute("""INSERT INTO retrievals(source_key,url,observed,sha256,bytes,status,reason,source_id,stream)
                          VALUES(?,?,?,?,?,'unavailable',?,?,?)""",
                       (row["key"], url, now, checksum, len(data) if checksum else None, reason, None, row["stream"]))
            source_event(db, row["stream"], row["key"], checksum, None, "rejected_retrieval", reason)
            db.execute("""UPDATE sources SET last_checked=?,next_due=?,
                          blocker=CASE WHEN state='investigate' THEN ? ELSE blocker END WHERE key=?""",
                       (now, now + DAY, "retrieval_unavailable:" + reason, row["key"]))
        return {"source_key": row["key"], "status": "unavailable", "reason": reason}


def search_page(data):
    from .qualification import unique_object

    obj = json.loads(data, object_pairs_hook=unique_object)
    records = obj["resultList"]["result"]
    hits, cursor = obj.get("hitCount"), obj.get("nextCursorMark")
    if type(hits) is not int or hits < 0 or type(records) is not list or len(records) > 10:
        raise ValueError("search_schema")
    if cursor is not None and (type(cursor) is not str or not 1 <= len(cursor) <= 2048 or not cursor.isascii() or not cursor.isprintable()):
        raise ValueError("search_cursor_schema")
    members = []
    for record in records:
        source, ident = record.get("source"), record.get("id")
        if (type(source) is not str or not re.fullmatch(r"[A-Z]{2,8}", source)
                or type(ident) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:-]{0,100}", ident)):
            raise ValueError("search_member_schema")
        members.append(source + ":" + ident)
    return hits, cursor, members


def save_search_page(db, stream, lane, state, now, url, sha, size, hits, next_cursor, members):
    window, cursor = state["key"], state["cursor"]
    previous = db.execute("SELECT expected_hits FROM search_pages WHERE window_key=? LIMIT 1", (window,)).fetchone()
    expected = previous["expected_hits"] if previous else hits
    member_status = {member: db.execute(
        "SELECT first_cursor FROM search_members WHERE window_key=? AND member_id=?", (window, member)).fetchone()
        for member in set(members)}
    overlap = len(set(members)) != len(members) or any(
        existing is not None and existing["first_cursor"] != cursor for existing in member_status.values())
    earlier_inconsistency = db.execute("SELECT 1 FROM search_pages WHERE window_key=? AND coverage='partial_index_inconsistent' LIMIT 1",
                                       (window,)).fetchone()
    inconsistent = hits != expected or overlap or earlier_inconsistency is not None
    count = 0
    for ident in sorted(member for member, existing in member_status.items() if existing is None):
        db.execute("INSERT INTO search_members VALUES(?,?,?)", (window, ident, cursor))
        if stream == "PCR-005" or not MED.fullmatch(ident):
            source_event(db, stream, None, sha, ident, "excluded_search_hit",
                         "completed_control_stream" if stream == "PCR-005" else "unsupported_literature_index")
            continue
        present = db.execute("SELECT 1 FROM sources WHERE stream=? AND kind='europepmc' AND (identifier=? OR source_id=?)",
                             (stream, ident, ident)).fetchone()
        if not present:
            add_source(db, {"stream": stream, "kind": "europepmc", "identifier": ident,
                            "question": "Does this indexed primary record resolve the registered metadata gap?",
                            "priority": 30, "next_action": "Qualify its public source metadata only"})
            count += 1
    seen = db.execute("SELECT count(*) FROM search_members WHERE window_key=?", (window,)).fetchone()[0]
    if not inconsistent and seen == hits and (members or (hits == 0 and not previous and cursor == "*")):
        coverage, resume = "bounded_window_exhausted", None
    else:
        loop = next_cursor is not None and db.execute(
            "SELECT 1 FROM search_pages WHERE window_key=? AND request_cursor=?", (window, next_cursor)).fetchone()
        if inconsistent or seen > hits:
            coverage = "partial_index_inconsistent"
        elif not members or next_cursor in (None, cursor) or loop:
            coverage = "partial_cursor_stalled"
        else:
            coverage = "partial_backfill_or_window"
        resume = next_cursor if members and next_cursor not in (None, cursor) and not loop else cursor
    db.execute("INSERT OR IGNORE INTO search_pages VALUES(?,?,?,?,?,?,?,?)",
               (window, cursor, sha, next_cursor, hits, expected, seen, coverage))
    update_search(db, state, lane, resume, next_utc_day(now), now, coverage, hits)
    db.execute("""INSERT INTO retrievals(source_key,url,observed,sha256,bytes,status,stream)
                  VALUES(?,?,?,?,?,'search_ok',?)""", (stream, url, now, sha, size, stream))
    return {"stream": stream, "lane": lane, "window_key": window, "cutoff": state["cutoff"],
            "window_start": state["window_start"], "new_leads": count, "hits": hits, "seen_unique_members": seen,
            "coverage": coverage, "sha256": sha}


def next_utc_day(timestamp):
    return (int(timestamp) // DAY + 1) * DAY


def window_state(stream, origin, start, cutoff):
    query = QUERIES[stream] + " AND FIRST_IDATE:[" + start + " TO " + cutoff + "]"
    return {"key": key_for([stream, query]), "stream": stream, "origin": origin, "query": query,
            "cursor": "*", "cutoff": cutoff, "window_start": start, "last_success": None,
            "coverage": "unattempted", "hits": None}


def update_search(db, state, lane, cursor, next_due, last_success, coverage, hits):
    db.execute("INSERT OR REPLACE INTO search_windows VALUES(?,?,?,?,?,?,?,?,?,?)", (
        state["key"], state["stream"], state["origin"], state["query"], cursor, state["cutoff"],
        state["window_start"], last_success, coverage, hits,
    ))
    db.execute("""INSERT OR REPLACE INTO searches(key,stream,query,cursor,cutoff,window_start,next_due,last_success,coverage,hits,lane)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (
        state["stream"] + ":" + lane, state["stream"], state["query"], cursor, state["cutoff"],
        state["window_start"], next_due, last_success, coverage, hits, lane,
    ))


def search(root, db, stream, fetcher=fetch, lane="recent"):
    if lane not in ("recent", "backfill"):
        raise ValueError("invalid discovery search lane")
    now = time.time()
    today = dt.datetime.fromtimestamp(now, dt.timezone.utc).date()
    old = db.execute("SELECT * FROM searches WHERE key=?", (stream + ":" + lane,)).fetchone()
    if old and old["next_due"] > now:
        return {"stream": stream, "lane": lane, "status": "not_due", "coverage": old["coverage"]}
    recent_start = (today - dt.timedelta(days=90)).isoformat()
    if lane == "recent":
        # A new day starts its own overlapping window, even if other windows are incomplete.
        state = window_state(stream, lane, recent_start, today.isoformat())
        retained = db.execute("SELECT * FROM search_windows WHERE key=?", (state["key"],)).fetchone()
        if retained is not None:
            state = retained
            if state["cursor"] is None:
                return {"stream": stream, "lane": lane, "status": "not_due", "coverage": state["coverage"]}
    else:
        seeded = db.execute("SELECT 1 FROM search_windows WHERE stream=? AND origin='backfill'", (stream,)).fetchone()
        if not seeded:
            state = window_state(stream, lane, "2010-01-01", recent_start)
        else:
            # A completed historical window releases this slot to the oldest incomplete daily window.
            state = db.execute("""SELECT * FROM search_windows WHERE stream=? AND cursor IS NOT NULL AND cutoff<?
                                  ORDER BY cutoff,window_start,key LIMIT 1""", (stream, today.isoformat())).fetchone()
            if state is None:
                return {"stream": stream, "lane": lane, "status": "no_pending_window",
                        "coverage": "bounded_window_exhausted"}
    cursor = state["cursor"]
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": state["query"], "format": "json", "resultType": "idlist", "pageSize": 10,
         "cursorMark": cursor, "sort": EPMC_INDEX_SORT})
    try:
        data = fetcher(url)
        hits, next_cursor, members = search_page(data)
        sha = blob(root, data)
        with db:
            return save_search_page(db, stream, lane, state, now, url, sha, len(data), hits, next_cursor, members)
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        with db:
            db.execute("INSERT INTO faults(observed,component,reason) VALUES(?,?,?)", (now, "search:" + stream + ":" + lane, type(error).__name__))
            update_search(db, state, lane, cursor, min(now + 3600, next_utc_day(now)),
                          state["last_success"], "unavailable", state["hits"])
        return {"stream": stream, "lane": lane, "status": "unavailable", "cutoff": state["cutoff"],
                "window_start": state["window_start"], "reason": type(error).__name__}


def discovery_allowed(root, deadline):
    from . import ledger
    db = ledger.connect(root)
    allowed = ledger.setting(db, "paused") == "0" and time.monotonic() < deadline
    db.close()
    return allowed


def discover(root, force=False, fetcher=fetch):
    from . import methods_watch

    db = connect(root)
    now = time.time()
    due = float(setting(db, "next_discovery") or 0)
    if not force and now < due:
        db.close(); return {"status": "not_due", "next_due": due}
    # A force request may refresh unchanged sources, but never bypasses admission
    # deduplication or search cursor's daily windows.
    sources = db.execute("SELECT * FROM sources WHERE next_due<=? ORDER BY priority,last_checked,stream LIMIT 12", (now,)).fetchall()
    deadline = time.monotonic() + 240
    reports, searches = [], []
    watch_due = float(setting(db, "next_methods_watch") or 0)
    watch = {"status": "not_due", "next_due": watch_due}
    if now >= watch_due:
        if discovery_allowed(root, deadline):
            watch = methods_watch.scan(root)
            setting(db, "next_methods_watch", now + DAY)
        else:
            watch = {"status": "bounded_deferred", "next_due": watch_due}
    streams = list(QUERIES)
    rotation = int(now // DAY) % len(streams)
    rotated = streams[rotation:] + streams[:rotation]
    # Fresh index coverage gets the first five requests. Rotate both lane orders,
    # so the same stream is not always deferred when the time budget is consumed.
    search_plan = [(stream, "recent") for stream in rotated] + [(stream, "backfill") for stream in reversed(rotated)]
    for stream, lane in search_plan:
        if not discovery_allowed(root, deadline):
            break
        searches.append(search(root, db, stream, fetcher, lane=lane))
    for row in sources:
        if not discovery_allowed(root, deadline):
            break
        reports.append(retrieve_source(root, db, row, fetcher))
    succeeded = watch["status"] == "inventory_verified" or any("sha256" in r for r in reports + searches)
    sources_unavailable = sum(r.get("status") == "unavailable" for r in reports)
    searches_unavailable = sum(r.get("status") == "unavailable" for r in searches)
    methods_unavailable = int(watch["status"] == "unavailable")
    partial = (len(reports) < len(sources) or len(searches) < len(search_plan)
               or sources_unavailable or methods_unavailable or watch["status"] == "bounded_deferred"
               or any(r.get("coverage") != "bounded_window_exhausted" for r in searches))
    setting(db, "next_discovery", next_utc_day(now))
    if succeeded: setting(db, "last_successful_discovery", now)
    report = {
        "status": ("partial" if partial else "completed") if succeeded else "unavailable",
        "started": now, "finished": time.time(), "sources": reports, "searches": searches, "methods_watch": watch,
        "unavailable": {"sources": sources_unavailable, "searches": searches_unavailable, "methods_watch": methods_unavailable},
        "new_leads": sum(r.get("new_leads", 0) for r in searches) + sum(r.get("linked_leads", 0) for r in reports),
        "changed_sources": sum(r.get("changed", False) for r in reports), "next_due": next_utc_day(now),
        "measurement_files_opened": 0, "coverage": "bounded_metadata_only; per-source failures and partial pagination retained",
    }
    atomic(Path(root) / "discovery/latest.json", report)
    atomic(Path(root) / "discovery" / (str(time.time_ns()) + ".json"), report)
    db.close()
    return report


def advance(root, fetcher=fetch):
    """At most two useful metadata qualifications, fair across streams.

    Known unresolved leads advance on dispatch, independently of the daily scan.
    Scientific rejection is retained until its evidence fingerprint changes.
    """
    from . import admission, ledger
    jobs = ledger.connect(root)
    pending = jobs.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0]
    jobs.close()
    if pending >= 2: return {"status": "queue_sufficient", "admissions": []}
    db = connect(root)
    selected = []
    # Already acquired metadata first, then one previously unresolved new source.
    rows = db.execute("SELECT * FROM sources WHERE state IN ('qualify','investigate') AND (state='qualify' OR next_due<=?) ORDER BY CASE state WHEN 'qualify' THEN 0 ELSE 1 END,priority,COALESCE(last_checked,0),key", (time.time(),)).fetchall()
    used = set()
    fetch_attempts = 0
    deadline = time.monotonic() + 60
    for row in rows:
        if not discovery_allowed(root, deadline): break
        if row["stream"] in used: continue
        if row["state"] == "investigate":
            if fetch_attempts >= 2: continue
            fetch_attempts += 1
            retrieve_source(root, db, row, fetcher)
            row = db.execute("SELECT * FROM sources WHERE key=?", (row["key"],)).fetchone()
        if row["state"] != "qualify": continue
        assignment = {"schema_version": 1, "assignment_type": "source_qualification", "protocol_version": "source-qualification-v1", "question_id": "source-qualification-v1:" + row["stream"] + ":" + row["source_id"], "question": row["question"], "stream": row["stream"], "inputs": [{"role": "primary", "source_id": row["source_id"], "sha256": row["blob_sha"], "size_bytes": row["bytes"], "format": row["format"]}]}
        try:
            result = admission.admit_assignment(Path(root), assignment)
            with db:
                db.execute("UPDATE sources SET state='admitted',job_key=?,next_action=? WHERE key=?", (result["key"], "Await independent metadata verification; scientific suitability remains separately gated", row["key"]))
            selected.append({"source_id": row["source_id"], **result})
        except (ValueError, OSError) as error:
            with db:
                db.execute("UPDATE sources SET state='blocked',blocker=?,next_action=? WHERE key=?", ("admission:" + type(error).__name__, "Reconsider only on changed evidence or reviewed validator repair", row["key"]))
                source_event(db, row["stream"], row["key"], row["blob_sha"], row["source_id"], "admission_rejected", type(error).__name__)
            selected.append({"source_id": row["source_id"], "status": "rejected", "reason": type(error).__name__})
        used.add(row["stream"])
        if len(selected) >= 2 - pending: break
    db.close()
    return {"status": "advanced" if selected else ("bounded_deferred" if rows else "exhausted_until_source_change"), "admissions": selected, "retrieval_attempts": fetch_attempts}
