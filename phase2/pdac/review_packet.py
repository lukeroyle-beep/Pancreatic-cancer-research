"""Read-only, hash-bound evidence for metadata-informed research planning.

No model call, scientific outcome access, admission, runtime initialization or
ledger mutation occurs here. Metadata qualifications do not establish biological
suitability, linked-file rights, independent cohorts or therapeutic effects.
"""
from contextlib import closing
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import time

from . import admission, qualification
from .common import canonical, key_for

POLICY_VERSION = "review-v1"
STREAMS = tuple(f"PCR-{i:03}" for i in range(1, 6))
MAX_PACKET_BYTES = 250_000
MAX_ITEMS = 40
MAX_ROWS = 20_000
MAX_RECORD_BYTES = 16_000
PROTOCOL = "source-qualification-v1"
SCOPE = "metadata-informed research planning; no biological validation, clinical evidence or permission to open outcomes"


def _json(raw):
    return json.loads(raw, object_pairs_hook=qualification.unique_object,
                      parse_constant=qualification.invalid_number)


def _bytes(path, limit=1_000_000):
    path = Path(path)
    if path.resolve() != path:
        raise ValueError("review evidence path must not traverse symlinks")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("review evidence must be a regular file")
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("review evidence file exceeds bound")
    return raw


def _pinned(root, config, name, *, optional=False):
    expected = config.get("snapshot_sha256", {}).get(name)
    path = root / "snapshot" / name
    if expected is None:
        if optional and not path.exists():
            return None, None
        raise ValueError("review snapshot file is not pinned: " + name)
    raw = _bytes(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("review snapshot checksum mismatch: " + name)
    return _json(raw), expected


def _connect(path):
    if not path.is_file() or path.resolve() != path:
        raise ValueError("review requires an existing regular ledger")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    return db


def _rows(db, query):
    rows = db.execute(query).fetchmany(MAX_ROWS + 1)
    if len(rows) > MAX_ROWS:
        raise ValueError("review ledger inventory exceeds bounded reader")
    return [dict(row) for row in rows]


def _record(kind, value):
    record = {"kind": kind, "scope": SCOPE, **value}
    return {"id": "evidence:" + key_for(record), **record}


def _fair(rows, limit=MAX_ITEMS):
    """Input order is preference order within a stream; all streams get a turn."""
    groups = {stream: [] for stream in STREAMS}
    for row in rows:
        groups[row["stream"]].append(row)
    selected = []
    while len(selected) < limit and any(groups.values()):
        for stream in STREAMS:
            if groups[stream] and len(selected) < limit:
                selected.append(groups[stream].pop(0))
    return selected


def _unique_records(kind, rows):
    unique = {}
    for row in rows:
        item = _record(kind, row)
        unique[item["id"]] = item
    return sorted(unique.values(), key=lambda item: (item.get("stream") or "", item["id"]))


def assignment_for(candidate):
    """Construct the only assignment type a review packet can nominate."""
    return {
        "schema_version": 1, "assignment_type": "source_qualification",
        "protocol_version": PROTOCOL,
        "question_id": f"{PROTOCOL}:{candidate['stream']}:{candidate['source_id']}",
        "question": candidate["question"], "stream": candidate["stream"],
        "inputs": [{"role": "primary", "source_id": candidate["source_id"],
                    "format": candidate["format"], "sha256": candidate["blob_sha"],
                    "size_bytes": candidate["bytes"]}],
    }


def _verified(root, row):
    spec = _json(row["spec"])
    if (type(spec) is not dict or spec.get("action") != "source_qualification_v1"
            or key_for(spec) != row["key"] or spec.get("stream") != row["stream"]):
        raise ValueError("review job specification custody mismatch")
    scientific_key = spec.get("scientific_key")
    if not admission.valid_hash(scientific_key):
        raise ValueError("review scientific identity missing")
    manifest_raw = _bytes(root / "admissions" / (scientific_key + ".json"))
    manifest = _json(manifest_raw)
    if key_for(manifest) != spec.get("manifest_sha256"):
        raise ValueError("review assignment manifest custody mismatch")
    admission.verify_manifest(root, manifest, scientific_key)
    if admission.job_spec(manifest) != spec:
        raise ValueError("review job is not the locked assignment")
    raw = _bytes(root / "results" / (row["key"] + ".json"))
    if sha256(raw).hexdigest() != row["output_hash"]:
        raise ValueError("review output checksum mismatch")
    result = _json(raw)
    expected = qualification.execute_qualification(root, manifest)
    if result != expected or result.get("verified") is not True:
        raise ValueError("review output does not reproduce pinned metadata interpretation")
    entry, = manifest["inputs"]
    evidence = _record("verified_metadata", {
        "stream": row["stream"], "source_id": entry["source_id"],
        "scientific_key": scientific_key, "job_key": row["key"],
        "source_payload_sha256": entry["sha256"], "output_sha256": row["output_hash"],
        "source_version": entry["source_version"],
        "source_metadata": result["source_metadata"],
        "evidence_decision": result["evidence_decision"],
        "verification_scope": result["verification"],
    })
    return manifest["locked_at"], evidence


def build_packet(root: Path, *, now: float | None = None) -> dict:
    """Return a deterministic semantic packet and separate runtime/time bindings.

    Bad individual records are retained as integrity exclusions; bad policy,
    context, ledger or baseline custody aborts packet construction. A caller must
    revalidate the packet and pause state before acting on a model proposal.
    """
    root = Path(root).absolute()
    if root.resolve() != root:
        raise ValueError("review runtime must be a canonical directory")
    observed = time.time() if now is None else now
    if type(observed) not in (float, int) or not math.isfinite(observed):
        raise ValueError("invalid review observation time")
    config_raw = _bytes(root / "config.json")
    config = _json(config_raw)
    revision = config.get("source_revision")
    if type(revision) is not str or not revision:
        raise ValueError("review runtime revision is required")
    catalog, protocol_source_hash = _pinned(root, config, "protocols.json")
    protocol = catalog["protocols"][PROTOCOL]
    if (protocol.get("assignment_type") != "source_qualification"
            or protocol.get("action") != "source_qualification_v1"):
        raise ValueError("review metadata protocol is not registered")
    baseline, baseline_hash = _pinned(root, config, "discovery-baseline.json")
    streams = [{name: item[name] for name in ("id", "question", "blocker", "next_action")}
               for item in baseline["streams"]]
    if sorted(item["id"] for item in streams) != list(STREAMS):
        raise ValueError("review requires exactly five baseline streams")
    streams.sort(key=lambda item: item["id"])
    context, context_hash = _pinned(root, config, "review-context.json", optional=True)
    findings = []
    if context is not None:
        if (type(context) is not dict or context.get("schema_version") != 1
                or type(context.get("findings")) is not list):
            raise ValueError("invalid pinned review context")
        for finding in context["findings"]:
            fields = {"stream", "summary", "source_document", "source_sha256", "source_ids", "classification", "limitations"}
            if (type(finding) is not dict or set(finding) != fields or finding.get("stream") not in STREAMS
                    or not admission.valid_hash(finding.get("source_sha256"))
                    or finding.get("classification") != "reviewed_project_finding"
                    or any(type(finding.get(name)) is not str or not 1 <= len(finding[name]) <= 10_000
                           for name in ("summary", "source_document"))
                    or any(type(finding.get(name)) is not list or len(finding[name]) > 50
                           or any(type(value) is not str or not 1 <= len(value) <= 2_000 for value in finding[name])
                           for name in ("source_ids", "limitations"))):
                raise ValueError("invalid pinned project finding")
            findings.append(_record("project_finding", {
                **finding, "context_sha256": context_hash,
                "scope": "pinned prior review statements; source document hash is provenance, not a reread of its contents",
            }))
        findings.sort(key=lambda item: (item["stream"], item["id"]))
    baseline_evidence = [_record("stream_baseline", {
        "stream": item["id"], **{key: value for key, value in item.items() if key != "id"},
        "source_sha256": baseline_hash,
    }) for item in streams]
    exclusions, candidates, evidence, candidate_evidence = [], [], [], {}
    with closing(_connect(root / "programme.sqlite3")) as programme, \
            closing(_connect(root / "jobs.sqlite3")) as jobs:
        source_rows = _rows(programme, "SELECT * FROM sources WHERE state='qualify' ORDER BY priority,key")
        job_rows = _rows(jobs, "SELECT * FROM jobs ORDER BY key")
        known = set()
        verified_total = 0
        for row in job_rows:
            try:
                spec = _json(row["spec"])
                if type(spec) is not dict:
                    raise ValueError("review job specification is not an object")
                if spec.get("scientific_key"):
                    known.add(spec["scientific_key"])
                if row["state"] != "verified" or spec.get("action") != "source_qualification_v1":
                    continue
                verified_total += 1
                locked_at, item = _verified(root, row)
                evidence.append((locked_at, item))
            except (ValueError, OSError, KeyError, TypeError, sqlite3.DatabaseError) as error:
                exclusions.append({"stream": row.get("stream"), "subject": row["key"],
                                   "stage": "verified_metadata", "reason": type(error).__name__})
        for row in source_rows:
            try:
                if (row["stream"] not in protocol["streams"] or not admission.valid_hash(row["key"])
                        or key_for([row["stream"], row["kind"], row["identifier"]]) != row["key"]
                        or {"geo": "geo_soft", "europepmc": "europepmc_core", "figshare": "figshare_article"}.get(row["kind"]) != row["format"]):
                    raise ValueError("review candidate source is not registered")
                candidate = {"id": row["key"], **{name: row[name] for name in (
                    "stream", "source_id", "blob_sha", "bytes", "format", "question")}}
                prepared = admission.prepare(root, assignment_for(candidate))
                if row["fingerprint"] != prepared["inputs"][0]["metadata_sha256"]:
                    raise ValueError("review candidate semantic fingerprint mismatch")
                if prepared["scientific_key"] in known:
                    continue
                candidate_record = _record("candidate_metadata", {
                    "stream": row["stream"], "source_id": row["source_id"],
                    "source_key": row["key"], "source_payload_sha256": row["blob_sha"],
                    "metadata_sha256": prepared["inputs"][0]["metadata_sha256"],
                    "source_metadata": qualification.semantic_metadata(
                        admission.read_input(root, assignment_for(candidate)["inputs"][0]),
                        row["format"], row["source_id"]),
                    "provider_retrieval": prepared["inputs"][0].get("provider_retrieval"),
                    "qualification_status": "acquired; independent worker qualification pending",
                })
                candidate["evidence_id"] = candidate_record["id"]
                candidate_evidence[candidate["id"]] = candidate_record
                candidates.append(candidate)
            except (ValueError, OSError, KeyError, TypeError, sqlite3.DatabaseError) as error:
                exclusions.append({"stream": row.get("stream"), "subject": row["key"],
                                   "stage": "candidate", "reason": type(error).__name__})
        negatives = _unique_records("negative_source_event", _rows(programme,
            "SELECT stream,source_key,response_sha,subject,disposition,reason FROM source_events "
            "WHERE disposition IN ('deferred','rejected_retrieval','excluded_search_hit','admission_rejected')"))
        coverage = _unique_records("search_coverage", _rows(programme,
            "SELECT stream,lane,query,window_start,cutoff,coverage,hits FROM searches"))
        failures = _unique_records("retrieval_failure", _rows(programme,
            "SELECT stream,source_key,source_id,status,reason FROM retrievals WHERE status!='ok'"))
    evidence.sort(key=lambda pair: (pair[0], pair[1]["id"]), reverse=True)
    eligible_evidence = [item for _, item in evidence]
    eligible_candidates = candidates
    selected_evidence = _fair([item for item in eligible_evidence if len(canonical(item)) <= MAX_RECORD_BYTES])
    selected_candidates = _fair([item for item in candidates if len(canonical(item)) + len(canonical(candidate_evidence[item["id"]])) <= MAX_RECORD_BYTES])
    content = {
        "policy_version": POLICY_VERSION, "runtime_revision": revision,
        "protocol_sha256": admission.protocol_digest(protocol),
        "baseline_sha256": baseline_hash, "context_sha256": context_hash, "streams": streams,
        "evidence": [], "candidates": selected_candidates,
        "negative_events": negatives[:MAX_ITEMS], "coverage": coverage[:MAX_ITEMS],
        "failures": failures[:MAX_ITEMS], "integrity_exclusions": _unique_records("integrity_exclusion", exclusions)[:MAX_ITEMS],
        "scope": SCOPE,
    }
    inventories = {"verified_metadata": eligible_evidence, "candidates": eligible_candidates,
                   "negative_events": negatives, "coverage": coverage, "failures": failures,
                   "integrity_exclusions": _unique_records("integrity_exclusion", exclusions)}

    def counts():
        content["evidence"] = (baseline_evidence + findings + selected_evidence
                               + [candidate_evidence[item["id"]] for item in content["candidates"]])
        content["counts"] = {}
        for name, items in inventories.items():
            selected = selected_evidence if name == "verified_metadata" else content[name]
            content["counts"][name] = {"eligible": len(items), "selected": len(selected),
                                      "omitted": len(items) - len(selected)}
        content["counts"]["verified_metadata_inventory"] = verified_total
        content["counts"]["acquired_candidate_inventory"] = len(source_rows)

    counts()
    while len(canonical(content)) > MAX_PACKET_BYTES - 2_000:
        removable = [name for name in inventories if (selected_evidence if name == "verified_metadata" else content[name])]
        if not removable:
            raise ValueError("mandatory review context exceeds packet bound")
        # Removing the tail retains round-robin representation across streams.
        name = max(removable, key=lambda name: len(canonical(selected_evidence if name == "verified_metadata" else content[name])))
        (selected_evidence if name == "verified_metadata" else content[name]).pop()
        counts()
    if _bytes(root / "config.json") != config_raw:
        raise ValueError("review runtime changed during capture")
    for name in ("protocols.json", "discovery-baseline.json", "review-context.json"):
        _pinned(root, config, name, optional=name == "review-context.json")
    packet = {
        "packet_id": key_for(content), "content": content, "observed_at": observed,
        "runtime_binding": {"root": str(root), "config_sha256": sha256(config_raw).hexdigest(),
                            "protocol_source_sha256": protocol_source_hash},
    }
    if len(canonical(packet)) > MAX_PACKET_BYTES:
        raise ValueError("review packet exceeds bound")
    return packet
