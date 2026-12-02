"""Offline coverage classification; no runtime, network or dispatch access."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from pdac.commissioning_coverage import coverage_acceptable


@pytest.fixture
def partial():
    return {"status": "partial", "reason": "partial", "discovery": {
        "status": "partial", "sources": [],
        "searches": [{"sha256": "a" * 64, "coverage": "partial_backfill_or_window",
                      "stream": "PCR-001", "lane": "recent", "hits": 11, "seen_unique_members": 10}],
        "methods_watch": {"status": "not_due", "next_due": 1},
        "unavailable": {"sources": 0, "searches": 0, "methods_watch": 0},
        "measurement_files_opened": 0}}


def test_completed_path_compatibility():
    assert coverage_acceptable({"status": "completed", "discovery": {"searches": [{"sha256": "fixture-search"}]}})


def test_completed_label_cannot_hide_blocked_admission_lock():
    assert not coverage_acceptable({"status": "completed", "recovery": {"blocked_locks": ["integrity failure"]}})


def test_normal_pagination_without_any_error_is_acceptable(partial):
    before = deepcopy(partial)
    assert coverage_acceptable(partial)
    assert partial == before


@pytest.mark.parametrize("reason", ["TimeoutError", "HTTPError", "URLError"])
def test_named_transport_deferrals_preserve_other_work(partial, reason):
    report = partial["discovery"]
    report["sources"] = [{"source_key": "b" * 64, "status": "unavailable", "reason": reason}]
    report["searches"].append({"stream": "PCR-002", "lane": "recent", "status": "unavailable", "reason": reason})
    report["unavailable"].update(sources=1, searches=1)
    assert coverage_acceptable(partial)


def test_challenge_is_unavailable_evidence_not_host_failure(partial):
    partial["discovery"]["methods_watch"] = {
        "status": "unavailable", "reason": "provider_browser_challenge", "status_code": 200,
        "content_type": "text/html", "index_response_hash_scope": "complete_body",
        "index_response_sha256": "c" * 64, "attachment_bodies_downloaded": 0}
    partial["discovery"]["unavailable"]["methods_watch"] = 1
    assert coverage_acceptable(partial)


def test_not_due_does_not_masquerade_as_current_search(partial):
    partial["discovery"]["searches"] = [{"status": "not_due", "coverage": "partial_backfill_or_window", "stream": "PCR-001", "lane": "recent"}]
    assert coverage_acceptable(partial)  # Outer pilot verifier still needs a current search.
    partial["discovery"]["searches"][0]["sha256"] = "a" * 64
    assert not coverage_acceptable(partial)


def test_not_due_prior_unavailability_is_retained_not_a_new_failure(partial):
    row = {"status": "not_due", "coverage": "unavailable", "stream": "PCR-002", "lane": "recent"}
    partial["discovery"]["searches"].append(row)
    assert coverage_acceptable(partial)
    assert partial["discovery"]["unavailable"]["searches"] == 0
    row["coverage"] = "unknown"
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("status", ["operationally_deferred", "operational_fault", "paused", "busy", "unavailable", None, 1, []])
def test_other_outer_states_are_not_coverage_aliases(partial, status):
    partial["status"] = status
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("reason", ["postflight_health", "preflight_health", "operator_pause",
    "process_group_cleanup_failed", "resource_pressure", "batch_budget", "runtime_or_health_measurement_error",
    "requested_pmid_mismatch", "metadata_redirect_refused", "independent_index_reader_disagreement",
    "ValueError", "OSError", "FileNotFoundError", "SomethingNew", None, 1, [], {}])
def test_unknown_or_protected_source_failures_are_rejected(partial, reason):
    partial["discovery"]["sources"] = [{"status": "unavailable", "reason": reason}]
    partial["discovery"]["unavailable"]["sources"] = 1
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("field", ["stream", "lane", "coverage", "status"])
@pytest.mark.parametrize("value", [[], {}, True, 1, None])
def test_search_unknown_types_return_false_not_exceptions(partial, field, value):
    partial["discovery"]["searches"][0][field] = value
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("reason", [[], {}, True, 1, None])
def test_watch_unknown_reason_types_reject(partial, reason):
    partial["discovery"]["methods_watch"] = {"status": "unavailable", "reason": reason, "attachment_bodies_downloaded": 0}
    partial["discovery"]["unavailable"]["methods_watch"] = 1
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("field,value", [("coverage", "partial_cursor_stalled"),
    ("coverage", "partial_index_inconsistent"), ("coverage", "unknown"),
    ("sha256", "not-a-hash"), ("hits", True), ("seen_unique_members", 12),
    ("reason", "operator_pause"), ("lane", "arbitrary"), ("stream", "PCR-006")])
def test_search_schema_and_cursor_anomalies_reject(partial, field, value):
    partial["discovery"]["searches"][0][field] = value
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("change", ["count", "boolean_count", "measurements", "boolean_measurements",
    "blocked_lock", "failure_class", "watch_unknown", "watch_ambiguous_defer", "attachment"])
def test_counts_boundary_and_integrity_fail_closed(partial, change):
    report = partial["discovery"]
    if change == "count": report["unavailable"]["sources"] = 1
    elif change == "boolean_count": report["unavailable"]["sources"] = False
    elif change == "measurements": report["measurement_files_opened"] = 1
    elif change == "boolean_measurements": report["measurement_files_opened"] = False
    elif change == "blocked_lock": partial["recovery"] = {"blocked_locks": ["integrity failure"]}
    elif change == "failure_class": partial["failure_class"] = "OSError"
    elif change == "watch_unknown": report["methods_watch"] = {"status": "unavailable", "reason": "unknown", "attachment_bodies_downloaded": 0}
    elif change == "watch_ambiguous_defer": report["methods_watch"] = {"status": "bounded_deferred", "next_due": 1}
    else: report["methods_watch"]["attachment_bodies_downloaded"] = 1
    assert not coverage_acceptable(partial)


@pytest.mark.parametrize("value", [None, [], "partial", 1, True])
def test_nonobjects_reject(value):
    assert not coverage_acceptable(value)


def test_retained_cycle_152_is_coverage_eligible_without_rewriting_receipt():
    base = Path(__file__).resolve().parents[2] / "research/phase2/evidence/commissioning-20261202"
    path, marker = base / "cycle-152.json", base / "commissioning-final.json"
    data = path.read_bytes()
    marker_bytes = marker.read_bytes()
    cycle, receipt = json.loads(data), json.loads(marker_bytes)
    assert cycle["cycle_id"] == 152 and receipt["status"] == "failed_paused"
    assert receipt["cycle"] == cycle and coverage_acceptable(cycle)
    assert path.read_bytes() == data and marker.read_bytes() == marker_bytes
