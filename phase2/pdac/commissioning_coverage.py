"""Pure classification of discovery coverage, never a release certificate.

Normal pagination and identified provider deferrals do not imply a worker or
host failure. Source/attempt identity, actual verification, current-revision
search evidence, health, custody and live ownership remain separate gates.
"""
import re

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_STREAMS = {f"PCR-{n:03}" for n in range(1, 6)}
_COVERAGE = {"bounded_window_exhausted", "partial_backfill_or_window"}
# These classes originate in the bounded provider-read paths. Generic OSError,
# ValueError, parse/schema errors and identity/security refusals are not aliases.
_TRANSPORT = {"TimeoutError", "HTTPError", "URLError"}


def _hash(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _count(value):
    return type(value) is int and value >= 0


def _one_of(value, allowed):
    return type(value) is str and value in allowed


def _search(row):
    if (type(row) is not dict or not _one_of(row.get("stream"), _STREAMS)
            or not _one_of(row.get("lane"), {"recent", "backfill"})
            or "failure_class" in row):
        return False
    if row.get("status") == "unavailable":
        return (_one_of(row.get("reason"), _TRANSPORT)
                and "sha256" not in row and "coverage" not in row)
    if "reason" in row:
        return False
    if "status" in row:
        # A not-due row reports retained coverage, not a newly attempted read.
        # Prior unavailability stays unresolved and cannot count as fresh search
        # evidence, but does not fabricate a new failure of this healthy pilot.
        return ("sha256" not in row and
                ((row["status"] == "not_due" and _one_of(row.get("coverage"), _COVERAGE | {"unavailable"}))
                 or (row["status"] == "no_pending_window" and row.get("coverage") == "bounded_window_exhausted")))
    if not _one_of(row.get("coverage"), _COVERAGE):
        return False
    if not _hash(row.get("sha256")):
        return False
    for field in ("hits", "seen_unique_members", "new_leads"):
        if field in row and not _count(row[field]):
            return False
    return not ("hits" in row and "seen_unique_members" in row
                and row["seen_unique_members"] > row["hits"])


def _source(row):
    if type(row) is not dict or "failure_class" in row:
        return False
    if row.get("status") == "unavailable":
        return _one_of(row.get("reason"), _TRANSPORT) and "sha256" not in row
    return ("status" not in row and "reason" not in row
            and _hash(row.get("sha256")) and _hash(row.get("semantic_sha256"))
            and _hash(row.get("source_key")) and type(row.get("source_id")) is str
            and bool(row["source_id"]) and ("changed" not in row or type(row["changed"]) is bool)
            and ("linked_leads" not in row or _count(row["linked_leads"])))


def _head(row):
    if type(row) is not dict or "failure_class" in row:
        return False
    if row.get("status") == "pdf_headers_declared":
        return (type(row.get("status_code")) is int and row["status_code"] == 200
                and row.get("content_type") == "application/pdf" and "reason" not in row)
    if row.get("status") != "unavailable":
        return False
    if "reason" in row:
        return _one_of(row["reason"], _TRANSPORT | {"approved_appendix_locator_absent"})
    return type(row.get("status_code")) is int and 200 <= row["status_code"] <= 599


def _watch(row):
    if type(row) is not dict or "failure_class" in row:
        return False
    if "attachment_bodies_downloaded" in row and (
            type(row["attachment_bodies_downloaded"]) is not int or row["attachment_bodies_downloaded"] != 0):
        return False
    state = row.get("status")
    if state == "not_due":
        return "reason" not in row
    if row.get("attachment_bodies_downloaded") != 0:
        return False
    if state == "inventory_verified":
        return ("reason" not in row and _hash(row.get("semantic_sha256"))
                and type(row.get("inventory")) is list and _head(row.get("methods_head")))
    if state != "unavailable":
        # bounded_deferred can mean a deadline OR an operator pause; the
        # historical record cannot distinguish them, so do not infer permission.
        return False
    reason = row.get("reason")
    if _one_of(reason, _TRANSPORT):
        return True
    if reason == "provider_http_status":
        return type(row.get("status_code")) is int and 400 <= row["status_code"] <= 599
    if reason == "provider_browser_challenge":
        return (type(row.get("status_code")) is int and row["status_code"] == 200
                and row.get("content_type") == "text/html"
                and row.get("index_response_hash_scope") == "complete_body"
                and _hash(row.get("index_response_sha256")))
    return False


def coverage_acceptable(cycle):
    """Return whether coverage alone is compatible with an otherwise valid pilot.

Keep the established completed path. Strictly classify partial reports; never
accept a generic partial/operational label or silently broaden unknown reasons.
This function does not read files, inspect a runtime, retry or change a pause.
"""
    if type(cycle) is not dict or "failure_class" in cycle:
        return False
    recovery = cycle.get("recovery", {})
    if (type(recovery) is not dict or type(recovery.get("blocked_locks", [])) is not list
            or recovery.get("blocked_locks")):
        return False
    if cycle.get("status") == "completed":
        return "reason" not in cycle
    if cycle.get("status") != "partial" or cycle.get("reason") != "partial":
        return False
    report = cycle.get("discovery")
    if (type(report) is not dict or report.get("status") != "partial"
            or "reason" in report or "failure_class" in report
            or type(report.get("measurement_files_opened")) is not int
            or report["measurement_files_opened"] != 0
            or type(report.get("searches")) is not list or type(report.get("sources")) is not list):
        return False
    searches, sources = report["searches"], report["sources"]
    if not all(_search(row) for row in searches) or not all(_source(row) for row in sources):
        return False
    if not _watch(report.get("methods_watch")):
        return False
    expected = {"searches": sum(r.get("status") == "unavailable" for r in searches),
                "sources": sum(r.get("status") == "unavailable" for r in sources),
                "methods_watch": int(report["methods_watch"]["status"] == "unavailable")}
    counts = report.get("unavailable")
    return (type(counts) is dict and set(counts) == set(expected)
            and all(_count(counts[k]) and counts[k] == v for k, v in expected.items()))
