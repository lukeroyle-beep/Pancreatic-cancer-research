"""Research-controller contracts using invented metadata and fixture turns only."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import sys

import pytest

import control
from pdac import admission, discovery, health, ledger, qualification, review, review_packet, review_transport, runner, standing
from pdac.common import atomic, canonical, digest, key_for, read
from test_review_packet import acquire, complete, fixture as packet_fixture


NOW = 1_000_000


def setup(root):
    root = packet_fixture(root)
    config = read(root / "config.json")
    config["mode"] = "fixture"
    atomic(root / "snapshot/review-policy.json", review.POLICY)
    config["snapshot_sha256"]["review-policy.json"] = digest(root / "snapshot/review-policy.json")
    atomic(root / "config.json", config)
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "0")
        ledger.setting(db, "released", "1")
    completed = complete(root, acquire(root, 123))
    candidate = acquire(root, 124, "PCR-002")
    return root, completed, candidate


def packet_for(root, identifier):
    with closing(review.connect(root)) as db:
        return json.loads(db.execute("SELECT packet FROM research_reviews WHERE id=?", (identifier,)).fetchone()[0])


def response(packet, *, actions=True):
    evidence = packet["content"]["evidence"]
    baselines = {item["stream"]: item["id"] for item in evidence if item["kind"] == "stream_baseline"}
    candidates = packet["content"]["candidates"][:1] if actions else []
    selected_streams = {item["stream"] for item in candidates}
    return {
        "packet_id": packet["packet_id"], "classification": "research_planning_proposal",
        "synthesis": "Metadata permit bounded follow-up while measurement suitability remains unresolved.",
        "assessments": [{
            "stream": stream,
            "disposition": "continue_metadata" if stream in selected_streams else "complete_existing_scope" if stream == "PCR-005" else "hold",
            "summary": "Retain the existing scientific boundary.",
            "evidence_ids": [baselines[stream]],
            "unknowns": ["The review does not establish new biological or clinical validity."],
        } for stream in review.STREAMS],
        "next_actions": [{"candidate_id": item["id"], "rationale": "Independently qualify the acquired public metadata.",
                          "evidence_ids": [item["evidence_id"]]} for item in candidates],
        "none_reason": None if candidates else "No further eligible metadata assignment is justified.",
        "reserved_decisions": [],
    }


def staged(root, *, now=NOW):
    receipt = review.stage(root, now=now)
    assert receipt["status"] == "blocked_capabilities"
    packet = packet_for(root, receipt["packet_id"])
    return packet, response(packet)


def table(root, name):
    with closing(review.connect(root)) as db:
        return [dict(row) for row in db.execute("SELECT * FROM " + name)]


def test_fixture_review_admits_one_existing_protocol_and_independent_readers_agree(tmp_path):
    root, existing, candidate_id = setup(tmp_path)
    packet, proposal = staged(root)
    assert proposal["next_actions"][0]["candidate_id"] == candidate_id
    result = review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    assert result["status"] == "accepted_metadata_plan"
    assert result["fixture_attempts"] == 1 and result["model_calls"] == 0
    applied = review.apply_pending(root, now=NOW + 2)
    assert applied["status"] == "applied"
    receipt = applied["selected_admission"]
    assert receipt["enqueued"] is True and receipt["key"] != existing["key"]
    manifest = read(root / "admissions" / (receipt["scientific_key"] + ".json"))
    assert manifest["action"] == "source_qualification_v1"
    assert manifest["stream"] == "PCR-002"
    result = qualification.execute_qualification(root, manifest)
    assert result["verified"] is True and result["kind"] == "fixture"
    assert result["evidence_decision"]["scientific_suitability"] == "unresolved"
    assert "MASKED_TEST_SENTINEL" not in canonical(result).decode()
    repeated = admission.admit_assignment(root, review.assignment(packet["content"]["candidates"][0]))
    assert repeated["key"] == receipt["key"] and repeated["enqueued"] is False
    assert review.apply_pending(root, now=NOW + 3)["status"] == "no_plan"
    assert review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 4)["status"] == "not_admitted"
    assert len(table(root, "research_review_attempts")) == 1
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2
        assert db.execute("SELECT state FROM jobs WHERE key=?", (existing["key"],)).fetchone()[0] == "verified"


def test_repeated_cycles_do_not_create_requests_or_model_calls(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path)
    monkeypatch.setattr(review_transport, "propose", lambda *_a, **_kw: pytest.fail("production model dispatch"))
    packet, _ = staged(root)
    for offset in (1, 900, 86400, 604800):
        assert review.stage(root, now=NOW + offset) == {"status": "unchanged", "packet_id": packet["packet_id"]}
    assert len(table(root, "research_reviews")) == 1
    assert table(root, "research_review_attempts") == []
    assert review.run_pending(root, now=NOW + 1)["status"] == "blocked_capabilities"
    assert table(root, "research_review_attempts") == []
    assert review.status(root)["model_calls"] == 0


@pytest.mark.parametrize("change", [
    "extra", "wrong_packet", "unknown_citation", "cross_stream", "unknown_candidate", "numeric_action",
    "duplicate_stream", "duplicate_candidate", "empty_uncertainty", "complete_biology", "wrong_classification",
    "uncited_candidate", "action_on_hold", "reserved_without_question", "pcr005_rerun",
])
def test_response_rejects_unbound_or_unauthorized_changes(tmp_path, change):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    if change == "extra": proposal["command"] = "run arbitrary code"
    elif change == "wrong_packet": proposal["packet_id"] = "f" * 64
    elif change == "unknown_citation": proposal["assessments"][0]["evidence_ids"] = ["evidence:" + "f" * 64]
    elif change == "cross_stream": proposal["assessments"][0]["evidence_ids"] = proposal["assessments"][1]["evidence_ids"]
    elif change == "unknown_candidate": proposal["next_actions"][0]["candidate_id"] = "f" * 64
    elif change == "numeric_action": proposal["next_actions"][0]["assignment_type"] = "published_control_replication"
    elif change == "duplicate_stream": proposal["assessments"][1] = deepcopy(proposal["assessments"][0])
    elif change == "duplicate_candidate": proposal["next_actions"] *= 2
    elif change == "empty_uncertainty": proposal["assessments"][0]["unknowns"] = []
    elif change == "complete_biology": proposal["assessments"][0]["disposition"] = "complete_existing_scope"
    elif change == "wrong_classification": proposal["classification"] = "scientifically_validated"
    elif change == "uncited_candidate": proposal["next_actions"][0]["evidence_ids"] = proposal["assessments"][1]["evidence_ids"]
    elif change == "action_on_hold": proposal["assessments"][1]["disposition"] = "hold"
    elif change == "reserved_without_question": proposal["assessments"][0]["disposition"] = "reserved_decision"
    else:
        proposal["next_actions"][0] = {"candidate_id": "pcr005-lockeddesign-paired-success", "rationale": "Rerun the archive.",
                                       "evidence_ids": proposal["assessments"][4]["evidence_ids"]}
    with pytest.raises(ValueError):
        review.validate_response(canonical(proposal), packet)


@pytest.mark.parametrize("corruption", ["duplicate_key", "nonfinite", "too_large"])
def test_parser_rejects_ambiguous_or_unbounded_responses(tmp_path, corruption):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    raw = canonical(proposal)
    if corruption == "duplicate_key": raw = b'{"packet_id":"' + packet["packet_id"].encode() + b'",' + raw[1:]
    elif corruption == "nonfinite": raw = raw.replace(b'"none_reason":null', b'"none_reason":NaN')
    else: raw += b" " * review.POLICY["maximum_response_bytes"]
    with pytest.raises(ValueError): review.validate_response(raw, packet)


def test_interactive_no_action_and_reserved_decision_are_not_execution_approval(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, _ = staged(root)
    proposal = response(packet, actions=False)
    row = proposal["assessments"][0]
    row["disposition"] = "reserved_decision"
    proposal["reserved_decisions"] = [{"stream": row["stream"], "category": "new_method",
        "question": "Should a separately preregistered method be considered?", "evidence_ids": row["evidence_ids"]}]
    result = review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    assert result["status"] == "reviewed_no_action" and result["reserved_decisions"] == 1
    assert result["origin"] == "interactive_import" and result["model_calls"] == 0
    assert review.apply_pending(root, now=NOW + 2)["status"] == "no_plan"
    assert review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 3)["duplicate"] is True
    assert table(root, "research_review_attempts") == []


@pytest.mark.parametrize("change", ["expired", "future", "candidate", "pause_generation", "packet"])
def test_acceptance_rechecks_packet_age_evidence_and_guard(tmp_path, change):
    root, _, candidate = setup(tmp_path)
    packet, proposal = staged(root)
    now = NOW + 1
    if change == "expired": now += review.POLICY["maximum_packet_age_seconds"]
    elif change == "future": now = NOW - 1
    elif change == "candidate":
        with closing(discovery.connect(root)) as db, db:
            db.execute("UPDATE sources SET fingerprint=? WHERE key=?", ("f" * 64, candidate))
    elif change == "pause_generation":
        with closing(ledger.connect(root)) as db: ledger.setting(db, "review_pause_generation", "1")
    else:
        changed = deepcopy(packet); changed["content"]["scope"] = "Forged scope"
        with closing(review.connect(root)) as db, db:
            db.execute("UPDATE research_reviews SET packet=? WHERE id=?", (canonical(changed).decode(), packet["packet_id"]))
    with pytest.raises(ValueError):
        review.import_review(root, packet["packet_id"], canonical(proposal), now=now)
    assert table(root, "research_review_attempts") == []


def test_accepted_plan_is_superseded_when_candidate_changes(tmp_path):
    root, _, candidate = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    with closing(discovery.connect(root)) as db, db:
        db.execute("UPDATE sources SET fingerprint=? WHERE key=?", ("f" * 64, candidate))
    assert review.apply_pending(root, now=NOW + 2)["status"] == "superseded"


def test_pause_defers_plan_and_generation_change_invalidates_it(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "1")
        ledger.setting(db, "review_pause_generation", "1")
    assert review.stage(root, now=NOW + 2)["status"] == "paused"
    assert review.apply_pending(root, now=NOW + 2)["status"] == "paused"
    with closing(ledger.connect(root)) as db: ledger.setting(db, "paused", "0")
    assert review.apply_pending(root, now=NOW + 3)["status"] == "superseded"


def test_full_queue_defers_without_spending_the_plan(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    with closing(ledger.connect(root)) as db:
        for n in range(2):
            ledger.add(db, {"stream": "PCR-003", "action": "fixture_queue", "protocol": "fixture", "priority": 3, "number": n})
    assert review.apply_pending(root, now=NOW + 2)["status"] == "queue_sufficient"
    assert table(root, "research_reviews")[0]["status"] == "accepted_metadata_plan"
    with closing(ledger.connect(root)) as db, db:
        db.execute("DELETE FROM jobs WHERE state='queued'")
    assert review.apply_pending(root, now=NOW + 3)["status"] == "applied"


def test_lost_admission_reply_recovers_existing_job_without_repeat(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    real_admit = admission.admit_assignment
    def lost_reply(*args, **kwargs):
        real_admit(*args, **kwargs)
        raise RuntimeError("simulated loss after durable enqueue")
    monkeypatch.setattr(admission, "admit_assignment", lost_reply)
    with pytest.raises(RuntimeError, match="simulated loss"):
        review.apply_pending(root, now=NOW + 2)
    assert table(root, "research_reviews")[0]["status"] == "applying"
    monkeypatch.setattr(admission, "admit_assignment", lambda *_a, **_kw: pytest.fail("duplicate admission"))
    result = review.apply_pending(root, now=NOW + 3)
    assert result["status"] == "applied"
    assert result["selected_admission"]["recovered"] is True
    assert result["selected_admission"]["enqueued"] is False
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2


def test_failed_fixture_turn_counts_toward_daily_and_weekly_limits(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    failed = review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 1, failure=True)
    assert failed["status"] == "rejected" and failed["fixture_attempts"] == 1
    assert table(root, "research_review_attempts")[0]["outcome"] == "TimeoutError"
    assert review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 2)["status"] == "not_admitted"
    # Force new semantic packets through real staging while keeping the previous
    # attempted reservation inside the rolling daily window by one second.
    def changed_review(number, now):
        acquire(root, number)
        with closing(discovery.connect(root)) as db, db:
            db.execute("INSERT INTO source_events(observed,stream,source_key,response_sha,subject,disposition,reason) VALUES(?,'PCR-001','x','y',?,'rejected_retrieval','changed context')", (number, str(number)))
        return staged(root, now=now)
    next_packet, next_proposal = changed_review(125, NOW + 86400)
    assert review.exercise_fixture(root, next_packet["packet_id"], canonical(next_proposal), now=NOW + 86400)["status"] == "not_admitted"
    assert review.exercise_fixture(root, next_packet["packet_id"], canonical(next_proposal), now=NOW + 86402, failure=True)["status"] == "rejected"
    third_packet, third_proposal = changed_review(126, NOW + 2 * 86400 + 3)
    assert review.exercise_fixture(root, third_packet["packet_id"], canonical(third_proposal), now=NOW + 2 * 86400 + 3, failure=True)["status"] == "rejected"
    fourth_packet, fourth_proposal = changed_review(127, NOW + 3 * 86400 + 4)
    assert review.exercise_fixture(root, fourth_packet["packet_id"], canonical(fourth_proposal), now=NOW + 3 * 86400 + 4)["status"] == "not_admitted"
    assert len(table(root, "research_review_attempts")) == 3
    assert {attempt["outcome"] for attempt in table(root, "research_review_attempts")} == {"TimeoutError"}


def test_fixture_interface_refuses_real_runtime_before_attempt(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    config = read(root / "config.json"); config["mode"] = "real"
    atomic(root / "config.json", config)
    with pytest.raises(ValueError, match="fixture runtime required"):
        review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    assert table(root, "research_review_attempts") == []


def test_corrupt_accepted_input_is_quarantined_and_other_discovery_can_advance(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    candidate, = packet["content"]["candidates"]
    (root / "inputs" / (candidate["blob_sha"] + ".blob")).write_bytes(b"corrupt")
    unrelated = acquire(root, 125, "PCR-003")
    assert review.apply_pending(root, now=NOW + 2)["status"] == "invalidated"
    assert table(root, "research_reviews")[0]["status"] == "invalidated"
    assert review.apply_pending(root, now=NOW + 3)["status"] == "no_plan"
    advanced = discovery.advance(root)
    assert advanced["status"] == "advanced"
    with closing(discovery.connect(root)) as db:
        selected = db.execute("SELECT state,job_key FROM sources WHERE key=?", (unrelated,)).fetchone()
        assert selected["state"] == "admitted" and selected["job_key"]


def test_acquired_lead_alone_waits_until_weekly_changed_evidence_review(tmp_path):
    root, _, _ = setup(tmp_path)
    staged(root)
    acquire(root, 125)
    assert review.stage(root, now=NOW + 86400)["status"] == "not_due"
    result = review.stage(root, now=NOW + 604800)
    assert result["status"] == "blocked_capabilities"
    assert result["trigger"] == "weekly_changed_evidence"
    assert len(table(root, "research_reviews")) == 2


def test_verified_batch_triggers_only_after_minimum_interval(tmp_path):
    root, _, _ = setup(tmp_path)
    staged(root)
    for number in range(200, 210):
        complete(root, acquire(root, number))
    assert review.stage(root, now=NOW + 86399)["status"] == "not_due"
    result = review.stage(root, now=NOW + 86400)
    assert result["status"] == "blocked_capabilities"
    assert result["trigger"] == "verified_metadata_batch"


def test_new_pinned_project_finding_triggers_context_review(tmp_path):
    root, _, _ = setup(tmp_path)
    staged(root)
    context = root / "snapshot/review-context.json"
    atomic(context, {"schema_version": 1, "findings": [{
        "stream": "PCR-004", "classification": "reviewed_project_finding",
        "summary": "An independently reviewed mapping question remains unresolved.",
        "source_document": "research/phase2/fixture-methods.md", "source_sha256": "a" * 64,
        "source_ids": ["FIGSHARE:123.v1"], "limitations": ["No numerical result"],
    }]})
    config = read(root / "config.json")
    config["snapshot_sha256"]["review-context.json"] = digest(context)
    atomic(root / "config.json", config)
    result = review.stage(root, now=NOW + 86400)
    assert result["trigger"] == "changed_research_context"


def test_review_lock_excludes_duplicate_staging_and_application(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    with runner.exclusive(root / "review.lock") as lock:
        assert lock is not None
        assert review.stage(root, now=NOW + 2)["status"] == "busy"
        assert review.apply_pending(root, now=NOW + 2)["status"] == "busy"
    assert review.apply_pending(root, now=NOW + 3)["status"] == "applied"


def test_expired_unattempted_packet_refreshes_binding_without_new_identity_or_attempt(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    identifier = packet["packet_id"]
    original_file_hash = digest(root / "reviews" / identifier / "evidence.json")
    original_row = table(root, "research_reviews")[0]
    assert len(table(root, "research_review_bindings")) == 1
    fresh = NOW + review.POLICY["maximum_packet_age_seconds"] + 1
    assert review.stage(root, now=fresh) == {"status": "unchanged", "packet_id": identifier}
    rebound, = table(root, "research_reviews")
    assert rebound["id"] == identifier and rebound["created"] == NOW
    assert rebound["bound_at"] == fresh
    assert rebound["packet"] == original_row["packet"]
    assert digest(root / "reviews" / identifier / "evidence.json") == original_file_hash
    bindings = table(root, "research_review_bindings")
    assert [row["observed"] for row in bindings] == [NOW, fresh]
    assert review.stage(root, now=fresh + 1)["status"] == "unchanged"
    assert len(table(root, "research_review_bindings")) == 2
    result = review.import_review(root, identifier, canonical(proposal), now=fresh + 2)
    assert result["status"] == "accepted_metadata_plan"
    assert review.import_review(root, identifier, canonical(proposal), now=fresh + 3)["duplicate"] is True
    assert table(root, "research_review_attempts") == []
    assert review.apply_pending(root, now=fresh + 4)["status"] == "applied"


def test_rejected_attempt_never_rebinds_or_retries_unchanged_evidence(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    identifier = packet["packet_id"]
    assert review.exercise_fixture(root, identifier, canonical(proposal), now=NOW + 1, failure=True)["status"] == "rejected"
    attempted = table(root, "research_review_attempts")
    for now in (NOW + 86401, NOW + 604801):
        assert review.stage(root, now=now) == {"status": "unchanged", "packet_id": identifier}
        assert review.exercise_fixture(root, identifier, canonical(proposal), now=now)["status"] == "not_admitted"
        with pytest.raises(ValueError, match="terminal or unavailable"):
            review.import_review(root, identifier, canonical(proposal), now=now)
    assert table(root, "research_review_attempts") == attempted
    assert len(table(root, "research_review_bindings")) == 1
    assert table(root, "research_reviews")[0]["bound_at"] == NOW


def test_pause_resume_rebinds_only_unattempted_request_and_preserves_guard_history(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    identifier = packet["packet_id"]
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "1")
        ledger.setting(db, "review_pause_generation", "1")
    assert review.stage(root, now=NOW + 1)["status"] == "paused"
    assert len(table(root, "research_review_bindings")) == 1
    with closing(ledger.connect(root)) as db: ledger.setting(db, "paused", "0")
    assert review.stage(root, now=NOW + 2) == {"status": "unchanged", "packet_id": identifier}
    bindings = table(root, "research_review_bindings")
    assert [json.loads(row["guard"])["pause_generation"] for row in bindings] == ["0", "1"]
    assert len(table(root, "research_reviews")) == 1
    assert review.import_review(root, identifier, canonical(proposal), now=NOW + 3)["status"] == "accepted_metadata_plan"
    assert table(root, "research_review_attempts") == []


def test_oserror_after_enqueue_preserves_applying_and_recovers_same_job(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    review.import_review(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    real_admit = admission.admit_assignment
    receipts = []
    def lost_os_reply(*args, **kwargs):
        receipts.append(real_admit(*args, **kwargs))
        raise OSError("simulated post-enqueue I/O failure")
    monkeypatch.setattr(admission, "admit_assignment", lost_os_reply)
    result = review.apply_pending(root, now=NOW + 2)
    assert result["status"] == "reconciliation_pending"
    row, = table(root, "research_reviews")
    assert row["status"] == "applying" and row["reason"] == "reconciliation_pending:OSError"
    assert len(receipts) == 1 and receipts[0]["enqueued"] is True
    monkeypatch.setattr(admission, "admit_assignment", lambda *_a, **_kw: pytest.fail("enqueue retried after ambiguity"))
    recovered = review.apply_pending(root, now=NOW + 3)
    assert recovered["status"] == "applied"
    assert recovered["selected_admission"]["key"] == receipts[0]["key"]
    assert recovered["selected_admission"]["recovered"] is True
    assert recovered["selected_admission"]["enqueued"] is False
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 2


@pytest.mark.parametrize("collection", ["negative_events", "failures"])
def test_negative_evidence_citations_are_valid_only_within_the_same_stream(tmp_path, collection):
    root, _, _ = setup(tmp_path)
    with closing(discovery.connect(root)) as db, db:
        db.execute("INSERT INTO source_events(observed,stream,source_key,response_sha,subject,disposition,reason) VALUES(1,'PCR-001','x','y','GSE999','rejected_retrieval','unavailable')")
        db.execute("INSERT INTO retrievals(source_key,url,observed,status,reason,source_id,stream) VALUES('x','https://example.invalid',1,'unavailable','TimeoutError','GSE999','PCR-001')")
    packet, proposal = staged(root)
    citation, = packet["content"][collection]
    assert citation["stream"] == "PCR-001"
    proposal["assessments"][0]["evidence_ids"] = [citation["id"]]
    assert review.validate_response(canonical(proposal), packet) == proposal
    proposal["assessments"][1]["evidence_ids"] = [citation["id"]]
    with pytest.raises(ValueError, match="cross-stream"):
        review.validate_response(canonical(proposal), packet)


@pytest.mark.parametrize("kind", ["oversized", "fifo", "symlink"])
def test_response_file_reader_rejects_oversized_and_nonregular_sources(tmp_path, kind):
    path = tmp_path / "proposal.json"
    if kind == "oversized": path.write_bytes(b" " * (review.POLICY["maximum_response_bytes"] + 1))
    elif kind == "fifo": os.mkfifo(path)
    else:
        target = tmp_path / "target.json"; target.write_bytes(b"{}")
        path.symlink_to(target)
    with pytest.raises(ValueError): review.read_response(path)


def test_excessive_json_nesting_is_rejected_and_charged_to_fixture_attempt(tmp_path):
    root, _, _ = setup(tmp_path)
    packet, _ = staged(root)
    raw = b"[" * 2000 + b"0" + b"]" * 2000
    assert len(raw) < review.POLICY["maximum_response_bytes"]
    # Python decoder implementations differ in whether this reaches structural
    # validation or raises RecursionError; either must yield a rejected attempt.
    with pytest.raises(ValueError):
        review.validate_response(raw, packet)
    result = review.exercise_fixture(root, packet["packet_id"], raw, now=NOW + 1)
    assert result["status"] == "rejected" and result["reason"] == "ValueError"
    attempt, = table(root, "research_review_attempts")
    assert attempt["outcome"] == "ValueError" and attempt["kind"] == "fixture"
    assert table(root, "research_reviews")[0]["status"] == "rejected"
    assert review.exercise_fixture(root, packet["packet_id"], raw, now=NOW + 2)["status"] == "not_admitted"


def test_cli_forwarding_preserves_response_symlink_for_frozen_reader_to_reject(tmp_path, monkeypatch):
    root = tmp_path / "runtime"; root.mkdir()
    target = tmp_path / "target.json"; target.write_bytes(b"{}")
    alias = tmp_path / "alias.json"; alias.symlink_to(target)
    forwarded = []
    (root / "config.json").write_text('{"mode":"fixture"}')
    monkeypatch.setattr(runner, "verify_snapshot", lambda _root: {"python": sys.executable, "mode": "fixture"})
    def capture_exec(executable, argv):
        forwarded.append((executable, argv))
        raise RuntimeError("fixture intercepted frozen control exec")
    monkeypatch.setattr(control.os, "execv", capture_exec)
    monkeypatch.setattr(sys, "argv", ["control", "--root", str(root), "review-import",
                                      "--packet-id", "a" * 64, "--response", str(alias)])
    with pytest.raises(RuntimeError, match="intercepted"):
        control.main()
    executable, argv = forwarded[0]
    assert executable == sys.executable
    assert str(root / "snapshot/control.py") in argv
    response_path = argv[argv.index("--response") + 1]
    assert response_path == str(alias.absolute())
    assert response_path != str(alias.resolve())
    with pytest.raises(ValueError): review.read_response(response_path)


def test_optional_proposal_export_error_retains_accepted_response_and_attempt(tmp_path, monkeypatch):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    real_atomic = review.atomic
    def fail_export(path, value):
        if path.name == "proposal.json": raise OSError("fixture report export unavailable")
        return real_atomic(path, value)
    monkeypatch.setattr(review, "atomic", fail_export)
    result = review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    assert result["status"] == "accepted_metadata_plan"
    assert result["proposal_file_saved"] is False
    row, = table(root, "research_reviews")
    assert row["status"] == "accepted_metadata_plan" and json.loads(row["response"]) == proposal
    attempt, = table(root, "research_review_attempts")
    assert attempt["outcome"] == "accepted"
    assert review.status(root)["latest_synthesis"]["proposal"] == proposal
    assert review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 2)["status"] == "not_admitted"
    assert review.apply_pending(root, now=NOW + 3)["status"] == "applied"


def test_review_selected_fixture_metadata_executes_through_real_worker(tmp_path, monkeypatch):
    """Actual local Snakemake/worker execution; invented data, no model or network."""
    monkeypatch.setattr(health, "probe", lambda *_a, **_kw: {"healthy": True, "reasons": [], "fixture_probe": True})
    monkeypatch.setattr(health, "resources", lambda *_a, **_kw: {
        "pressure": 1, "available_percent": 50, "free_bytes": 40_000_000_000,
        "rss_bytes": 10_000_000, "runtime_bytes": 1_000_000,
    })
    monkeypatch.setattr(discovery, "fetch", lambda *_a, **_kw: pytest.fail("network forbidden in fixture integration"))
    monkeypatch.setattr(review_transport, "propose", lambda *_a, **_kw: pytest.fail("model forbidden in fixture integration"))
    source = Path(__file__).resolve().parents[1]
    prior = tmp_path / "original"
    runner.initialize(prior, source, "fixture")
    runner.resume(prior)
    assert runner.dispatch(prior)["status"] == "verified"
    original_receipt = runner.status(prior)
    root = tmp_path / "successor"
    runner.initialize(root, source, "fixture", predecessor=prior)
    runner.resume(root)
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "released", "1")  # Synthetic release only; no production attestation.
    assert runner.status(root)["jobs"] == []
    candidate_id = acquire(root, 124, "PCR-002")
    packet, proposal = staged(root)
    assert proposal["next_actions"][0]["candidate_id"] == candidate_id
    accepted = review.exercise_fixture(root, packet["packet_id"], canonical(proposal), now=NOW + 1)
    assert accepted["status"] == "accepted_metadata_plan"
    applied = review.apply_pending(root, now=NOW + 2)
    assert applied["status"] == "applied"
    admitted = applied["selected_admission"]
    executed = runner.dispatch(root)
    assert executed["status"] == "verified" and executed["key"] == admitted["key"]
    output = root / "results" / (admitted["key"] + ".json")
    result = read(output)
    assert result["kind"] == "fixture" and result["verified"] is True
    assert result["evidence_decision"]["scientific_suitability"] == "unresolved"
    standing.sync_results(root)
    with closing(discovery.connect(root)) as db:
        assert db.execute("SELECT state FROM sources WHERE key=?", (candidate_id,)).fetchone()[0] == "qualified_metadata"
    before = digest(output), output.stat().st_mtime_ns
    assert review.apply_pending(root, now=NOW + 3)["status"] == "no_plan"
    assert runner.dispatch(root)["status"] == "idle"
    assert (digest(output), output.stat().st_mtime_ns) == before
    assert runner.status(root)["jobs"][0]["attempts"] == 1
    assert runner.status(prior) == original_receipt
    assert review.status(root)["fixture_attempts"] == 1
    assert review.status(root)["model_calls"] == 0


def test_wire_schema_uses_core_provider_subset_and_retains_exact_classification():
    schema = review.wire_schema()
    assert schema["description"] == review_transport.RESPONSE_CONTRACT
    allowed = {"type", "properties", "required", "additionalProperties", "items", "enum", "anyOf", "description"}
    def check(node):
        assert set(node) <= allowed
        if "properties" in node:
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
            for child in node["properties"].values(): check(child)
        if "items" in node: check(node["items"])
        for child in node.get("anyOf", []): check(child)
    check(schema)
    assert schema["properties"]["classification"]["enum"] == ["research_planning_proposal"]
    assert schema["properties"]["assessments"]["items"]["properties"]["stream"]["enum"] == list(review.STREAMS)


@pytest.mark.parametrize("change", ["duplicate_citation", "missing_stream", "long_text", "bad_packet_identity"])
def test_wire_schema_simplification_does_not_relax_local_validation(tmp_path, change):
    root, _, _ = setup(tmp_path)
    packet, proposal = staged(root)
    assert read(root / "reviews" / packet["packet_id"] / "wire-schema.json") == review.wire_schema(packet)
    if change == "duplicate_citation":
        proposal["assessments"][0]["evidence_ids"] *= 2
    elif change == "missing_stream": proposal["assessments"].pop()
    elif change == "long_text": proposal["synthesis"] = "x" * 1601
    else: proposal["packet_id"] = "not-the-pinned-packet"
    with pytest.raises(ValueError): review.validate_response(canonical(proposal), packet)


def test_packet_wire_schema_binds_stream_evidence_and_exact_candidate(tmp_path):
    import jsonschema
    root, _, _ = setup(tmp_path)
    packet = review_packet.build_packet(root, now=NOW)
    schema = review.wire_schema(packet)
    assert schema["description"] == review_transport.RESPONSE_CONTRACT
    jsonschema.Draft202012Validator.check_schema(schema)
    proposal = response(packet)
    jsonschema.validate(proposal, schema)
    assert review.validate_response(canonical(proposal), packet) == proposal
    assert schema["properties"]["packet_id"]["enum"] == [packet["packet_id"]]
    for branch in schema["properties"]["assessments"]["items"]["anyOf"]:
        props = branch["properties"]
        stream, = props["stream"]["enum"]
        allowed = props["evidence_ids"]["items"]["enum"]
        evidence = {e["id"]:e for collection in ("evidence", "negative_events", "coverage", "failures", "integrity_exclusions")
                    for e in packet["content"].get(collection, [])}
        assert all(evidence[e]["stream"] == stream for e in allowed)
        assert ("complete_existing_scope" in props["disposition"]["enum"]) == (stream == "PCR-005")
    for branch in schema["properties"]["next_actions"]["items"]["anyOf"]:
        candidate_id, = branch["properties"]["candidate_id"]["enum"]
        candidate = next(c for c in packet["content"]["candidates"] if c["id"] == candidate_id)
        assert branch["properties"]["evidence_ids"]["items"]["enum"] == [candidate["evidence_id"]]


@pytest.mark.parametrize("change", ["packet", "cross_stream", "biological_completion", "candidate", "candidate_citation"])
def test_packet_wire_schema_rejects_wrong_identity_choices(tmp_path, change):
    import jsonschema
    root, _, _ = setup(tmp_path)
    packet = review_packet.build_packet(root, now=NOW)
    proposal = response(packet)
    if change == "packet": proposal["packet_id"] = "f" * 64
    elif change == "cross_stream": proposal["assessments"][0]["evidence_ids"] = proposal["assessments"][1]["evidence_ids"]
    elif change == "biological_completion": proposal["assessments"][0]["disposition"] = "complete_existing_scope"
    elif change == "candidate": proposal["next_actions"][0]["candidate_id"] = "f" * 64
    else: proposal["next_actions"][0]["evidence_ids"] = proposal["assessments"][1]["evidence_ids"]
    with pytest.raises(jsonschema.ValidationError): jsonschema.validate(proposal, review.wire_schema(packet))
    with pytest.raises(ValueError): review.validate_response(canonical(proposal), packet)


@pytest.mark.parametrize("change", ["action_disposition", "none_reason", "reserved_question", "duplicate_stream", "duplicate_citation"])
def test_explicit_cross_field_contract_keeps_local_gates_authoritative(tmp_path, change):
    root, _, _ = setup(tmp_path)
    packet = review_packet.build_packet(root, now=NOW)
    proposal = response(packet)
    if change == "action_disposition": proposal["assessments"][1]["disposition"] = "hold"
    elif change == "none_reason": proposal["none_reason"] = "Contradicts the selected action."
    elif change == "reserved_question": proposal["assessments"][0]["disposition"] = "reserved_decision"
    elif change == "duplicate_stream": proposal["assessments"][0] = deepcopy(proposal["assessments"][1])
    else: proposal["assessments"][0]["evidence_ids"] *= 2
    with pytest.raises(ValueError): review.validate_response(canonical(proposal), packet)
    description = review.wire_schema(packet)["description"]
    for rule in ("continue_metadata", "candidate.evidence_id", "none_reason", "JSON null", "reserved_decisions", "24000", "exactly once", "distinct"):
        assert rule in description


def test_packet_wire_schema_no_candidates_allows_empty_actions_without_inventing_ids(tmp_path):
    import jsonschema
    root, _, _ = setup(tmp_path)
    packet = review_packet.build_packet(root, now=NOW)
    packet["content"]["candidates"] = []
    packet["packet_id"] = key_for(packet["content"])
    schema = review.wire_schema(packet)
    proposal = response(packet, actions=False)
    jsonschema.validate(proposal, schema)
    assert review.validate_response(canonical(proposal), packet) == proposal
    assert "NO eligible candidates" in schema["properties"]["next_actions"]["description"]


def test_packet_wire_schema_allows_metadata_action_and_same_stream_human_question(tmp_path):
    import jsonschema
    root, _, _ = setup(tmp_path)
    packet = review_packet.build_packet(root, now=NOW)
    proposal = response(packet)
    selected = packet["content"]["candidates"][0]
    proposal["reserved_decisions"] = [{"stream": selected["stream"], "category": "new_method",
        "question": "Which further protocol review is needed before opening any scientific outcomes?",
        "evidence_ids": [selected["evidence_id"]]}]
    jsonschema.validate(proposal, review.wire_schema(packet))
    assert review.validate_response(canonical(proposal), packet) == proposal
    # A different stream can also use reserved_decision with a concrete question.
    row = proposal["assessments"][0]
    row["disposition"] = "reserved_decision"
    proposal["reserved_decisions"].append({"stream": row["stream"], "category": "new_method",
        "question": "What scoring normalization must a human reviewer establish before analysis?",
        "evidence_ids": row["evidence_ids"]})
    jsonschema.validate(proposal, review.wire_schema(packet))
    assert review.validate_response(canonical(proposal), packet) == proposal
