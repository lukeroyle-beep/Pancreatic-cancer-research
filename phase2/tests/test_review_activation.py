"""Review activation contracts; invented custody, fake transport, no model calls.

The launchd test exercises the scheduled-cycle code path with a local metadata
executor. It is not evidence of a real timer firing or a provider model turn.
"""
from contextlib import closing
import json

import pytest

from pdac import discovery, health, ledger, qualification, review, review_transport, runner, standing
from pdac.common import atomic, canonical, digest, read
from test_review import packet_for, response, table
from test_review_packet import acquire, complete, fixture as packet_fixture


AUTHORIZATION = "Synthetic test authorization for one subscription review pilot and conditional activation."


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    clock = [1_800_000_000.0]
    monkeypatch.setattr(review.time, "time", lambda: clock[0])
    root = packet_fixture(tmp_path / "runtime")
    config = read(root / "config.json")
    atomic(root / "snapshot/review-policy.json", review.POLICY)
    config["snapshot_sha256"]["review-policy.json"] = digest(root / "snapshot/review-policy.json")
    atomic(root / "config.json", config)
    with closing(ledger.connect(root)) as db:
        ledger.setting(db, "paused", "0")
        ledger.setting(db, "released", "1")
    complete(root, acquire(root, 123))
    candidate = acquire(root, 124, "PCR-002")
    monkeypatch.setattr(runner, "verify_snapshot", lambda root, **_kw: read(root / "config.json"))
    monkeypatch.setattr(health, "probe", lambda *_a, **_kw: {"healthy": True, "reasons": []})
    monkeypatch.setattr(review_transport, "production_admission", lambda *_a, **_kw: {"status": "ready"})
    monkeypatch.setattr(review_transport, "propose", lambda *_a, **_kw: pytest.fail("unexpected transport call"))
    return root, clock, candidate


def fake_transport(monkeypatch, *, actions=True, failure=None, initial_counts=None):
    calls = []
    initial_counts = initial_counts or {"reservations": 0, "dispatch_attempts": 0, "completed": 0}

    def propose(root, packet, schema, *, timeout, on_dispatch, on_complete, on_checkpoint=None):
        assert timeout == 300
        assert schema == review.wire_schema(packet)
        assert read(root / "config.json")["mode"] == "real"
        assert review.attempt_counts(root)["reservations"] == initial_counts["reservations"] + len(calls) + 1
        calls.append(packet["packet_id"])
        if on_checkpoint is not None:
            on_checkpoint()
        if failure == "before_dispatch":
            raise OSError("synthetic startup failure")
        receipt = {"thread_id": "synthetic-thread", "turn_request_id": 7,
                   "model": review.POLICY["model"], "effort": review.POLICY["reasoning_effort"],
                   "tier": "standard", "wire_tier": "default", "account_fingerprint": "a" * 64}
        on_dispatch(receipt)
        assert review.attempt_counts(root)["dispatch_attempts"] == initial_counts["dispatch_attempts"] + len(calls)
        if failure == "after_dispatch":
            raise TimeoutError("synthetic response loss")
        if failure != "missing_completion":
            on_complete({**receipt, "turn_id": "synthetic-turn", "status": "completed"})
            assert review.attempt_counts(root)["completed"] == initial_counts["completed"] + len(calls)
        if failure == "invalid_response":
            return b'{"classification":"scientific_approval"}'
        return canonical(response(packet, actions=actions))

    monkeypatch.setattr(review_transport, "propose", propose)
    return calls


def expect_counts(root, reservations=0, dispatch=0, completed=0, accepted=0):
    assert review.attempt_counts(root) == {
        "reservations": reservations, "dispatch_attempts": dispatch,
        "completed": completed, "accepted": accepted,
    }


def negative_event(root, number):
    with closing(discovery.connect(root)) as db, db:
        db.execute("INSERT INTO source_events(observed,stream,source_key,response_sha,subject,disposition,reason) VALUES(?,?,?,?,?,?,?)",
                   (review.time.time(), "PCR-001", f"source-{number}", None,
                    f"GSE{number}", "rejected_retrieval", f"synthetic negative {number}"))


def test_fresh_runtime_cannot_dispatch_even_with_available_transport(runtime):
    root, _, _ = runtime
    assert review.activation_status(root)["state"] == "awaiting_commissioning"
    review.stage(root)
    result = review.run_pending(root)
    assert result["status"] != "accepted_metadata_plan"
    expect_counts(root)
    assert review.activation_status(root)["state"] == "awaiting_commissioning"
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)


@pytest.mark.parametrize("actions", [True, False])
def test_one_successful_pilot_is_required_for_activation_and_never_retried(runtime, monkeypatch, actions):
    root, _, _ = runtime
    calls = fake_transport(monkeypatch, actions=actions)
    before_guard = review.guard(root)
    result = review.commission(root, AUTHORIZATION)
    assert result["status"] == ("accepted_metadata_plan" if actions else "reviewed_no_action")
    assert result["scientific_approval"] is False
    assert review.activation_status(root)["state"] == "pilot_passed"
    expect_counts(root, 1, 1, 1, 1)
    assert review.guard(root) == before_guard
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0] == 0
    assert review.commission(root, AUTHORIZATION)["status"] == "pilot_already_consumed"
    assert review.run_pending(root)["status"] != "accepted_metadata_plan"
    assert len(calls) == 1
    assert review.activate(root, AUTHORIZATION)["status"] == "active"
    assert review.activate(root, AUTHORIZATION)["duplicate"] is True
    assert review.activation_status(root)["state"] == "active"
    assert review.status(root)["model_calls"] == 1
    expect_counts(root, 1, 1, 1, 1)


@pytest.mark.parametrize("failure,dispatch,completed", [
    ("before_dispatch", 0, 0), ("after_dispatch", 1, 0), ("invalid_response", 1, 1),
])
def test_failed_pilot_consumes_one_reservation_and_cannot_be_retried(runtime, monkeypatch, failure, dispatch, completed):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, failure=failure)
    assert review.commission(root, AUTHORIZATION)["status"] == "rejected"
    expect_counts(root, 1, dispatch, completed, 0)
    assert review.status(root)["model_calls"] == dispatch
    assert review.activation_status(root)["state"] == "held"
    clock[0] += 604801
    assert review.commission(root, AUTHORIZATION)["status"] == "pilot_already_consumed"
    review.run_pending(root)
    assert len(calls) == 1
    expect_counts(root, 1, dispatch, completed, 0)
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)


def test_missing_transport_completion_never_allows_activation(runtime, monkeypatch):
    root, _, _ = runtime
    fake_transport(monkeypatch, failure="missing_completion")
    review.commission(root, AUTHORIZATION)
    assert review.activation_status(root)["state"] != "active"
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)
    assert review.attempt_counts(root)["completed"] == 0


def test_hold_during_pilot_cannot_be_overwritten_by_successful_completion(runtime, monkeypatch):
    root, _, _ = runtime
    fake_transport(monkeypatch)
    valid_transport = review_transport.propose

    def held_during_turn(*args, **kwargs):
        raw = valid_transport(*args, **kwargs)
        review.hold(root, "synthetic incident during pilot")
        return raw

    monkeypatch.setattr(review_transport, "propose", held_during_turn)
    review.commission(root, AUTHORIZATION)
    assert review.activation_status(root)["state"] == "held"
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)
    expect_counts(root, 1, 1, 1, 0)


def test_hold_at_activation_transition_dominates_previously_valid_checks(runtime, monkeypatch):
    root, _, _ = runtime
    fake_transport(monkeypatch)
    review.commission(root, AUTHORIZATION)
    validate = review.validate_response

    def hold_after_validation(raw, packet):
        proposal = validate(raw, packet)
        review.hold(root, "synthetic incident at activation transition")
        return proposal

    monkeypatch.setattr(review, "validate_response", hold_after_validation)
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)
    assert review.activation_status(root)["state"] == "held"
    expect_counts(root, 1, 1, 1, 1)


@pytest.mark.parametrize("blocker,expected", [
    ("paused", "paused"), ("unreleased", "paused"),
    ("transport", "blocked_capabilities"), ("health", "operationally_deferred"),
    ("queue", "queue_sufficient"), ("held", "pilot_already_consumed"),
])
def test_pilot_preconditions_block_before_any_reservation(runtime, monkeypatch, blocker, expected):
    root, _, _ = runtime
    if blocker in {"paused", "unreleased"}:
        with closing(ledger.connect(root)) as db:
            ledger.setting(db, "paused" if blocker == "paused" else "released", "1" if blocker == "paused" else "0")
    elif blocker == "transport":
        monkeypatch.setattr(review_transport, "production_admission", lambda *_a, **_kw: {"status": "blocked_capabilities"})
    elif blocker == "health":
        monkeypatch.setattr(health, "probe", lambda *_a, **_kw: {"healthy": False, "reasons": ["health_measurement_unavailable"]})
    elif blocker == "queue":
        with closing(ledger.connect(root)) as db:
            for i in range(2):
                ledger.add(db, {"stream": "PCR-001", "protocol": "fixture-only", "priority": 1, "id": i})
    else:
        review.hold(root, "synthetic incident requires review")
    assert review.commission(root, AUTHORIZATION)["status"] == expected
    expect_counts(root)


@pytest.mark.parametrize("blocker", ["fixture", "snapshot"])
def test_pilot_requires_real_mode_and_frozen_execution(runtime, monkeypatch, blocker):
    root, _, _ = runtime
    if blocker == "fixture":
        config = read(root / "config.json")
        config["mode"] = "fixture"
        atomic(root / "config.json", config)
    else:
        def invalid_snapshot(*_a, **_kw):
            raise ValueError("synthetic frozen source mismatch")
        monkeypatch.setattr(runner, "verify_snapshot", invalid_snapshot)
    with pytest.raises(ValueError):
        review.commission(root, AUTHORIZATION)
    expect_counts(root)


def test_cycle_exclusion_prevents_pilot_racing_worker(runtime):
    root, _, _ = runtime
    with runner.exclusive(root / "cycle.lock") as lock:
        assert lock is not None
        assert review.commission(root, AUTHORIZATION)["status"] == "busy"
    expect_counts(root)


def test_hold_during_preflight_cannot_be_overwritten_by_starting_pilot(runtime, monkeypatch):
    root, _, _ = runtime

    def held_during_health(*_a, **_kw):
        review.hold(root, "synthetic incident during pilot preflight")
        return {"healthy": True, "reasons": []}

    monkeypatch.setattr(health, "probe", held_during_health)
    with pytest.raises(ValueError):
        review.commission(root, AUTHORIZATION)
    assert review.activation_status(root)["state"] == "held"
    expect_counts(root)


@pytest.mark.parametrize("change", ["pause_resume", "evidence", "config", "expired", "hold", "receipt", "health", "transport"])
def test_activation_requires_unchanged_exact_completed_pilot(runtime, monkeypatch, change):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch)
    assert review.commission(root, AUTHORIZATION)["status"] == "accepted_metadata_plan"
    if change == "pause_resume":
        runner.pause(root, "synthetic pause")
        runner.resume(root)
    elif change == "evidence":
        acquire(root, 125, "PCR-003")
    elif change == "config":
        config = read(root / "config.json")
        config["source_revision"] = "b" * 40
        atomic(root / "config.json", config)
    elif change == "expired":
        clock[0] += 86401
    elif change == "hold":
        review.hold(root, "synthetic incident")
    elif change == "receipt":
        with closing(review.connect(root)) as db, db:
            db.execute("UPDATE research_review_attempts SET completed=NULL")
    elif change == "health":
        monkeypatch.setattr(health, "probe", lambda *_a, **_kw: {"healthy": False})
    else:
        monkeypatch.setattr(review_transport, "production_admission", lambda *_a, **_kw: {"status": "blocked_capabilities"})
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)
    assert review.activation_status(root)["state"] != "active"
    assert len(calls) == 1


def test_interactive_import_cannot_substitute_for_the_production_pilot(runtime):
    root, _, _ = runtime
    staged = review.stage(root)
    packet = packet_for(root, staged["packet_id"])
    assert review.import_review(root, packet["packet_id"], canonical(response(packet)))["status"] == "accepted_metadata_plan"
    with pytest.raises(ValueError):
        review.activate(root, AUTHORIZATION)
    expect_counts(root)


@pytest.mark.parametrize("tamper", [
    "packet_content", "packet_id", "packet_json", "response", "dispatch_boundary",
    "transport_missing", "transport_json", "completion_missing", "thread_id",
    "turn_request_id", "model", "tier", "completion_status", "turn_id",
    "thread_id_type", "turn_request_id_type", "turn_id_type", "account_mismatch", "account_type",
])
def test_active_lane_holds_when_exact_pilot_custody_is_tampered(runtime, monkeypatch, tamper):
    root, _, _ = runtime
    calls = fake_transport(monkeypatch)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    identifier = review.activation_status(root)["pilot_id"]
    with closing(review.connect(root)) as db, db:
        if tamper.startswith("packet"):
            packet = packet_for(root, identifier)
            if tamper == "packet_content":
                packet["content"]["streams"][0]["scope"] = "synthetic custody mutation"
            elif tamper == "packet_id":
                packet["packet_id"] = "f" * 64
            value = "{" if tamper == "packet_json" else canonical(packet).decode()
            db.execute("UPDATE research_reviews SET packet=? WHERE id=?", (value, identifier))
        elif tamper == "response":
            db.execute("UPDATE research_reviews SET response='{}' WHERE id=?", (identifier,))
        elif tamper == "dispatch_boundary":
            db.execute("UPDATE research_review_attempts SET dispatch_started=NULL WHERE review_id=?", (identifier,))
        else:
            receipt = json.loads(db.execute("SELECT transport_receipt FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()[0])
            if tamper == "completion_missing":
                receipt.pop("completion")
            elif tamper == "thread_id":
                receipt["completion"]["thread_id"] = "different-thread"
            elif tamper == "turn_request_id":
                receipt["completion"]["turn_request_id"] += 1
            elif tamper == "model":
                receipt["completion"]["model"] = "unapproved-model"
            elif tamper == "tier":
                receipt["completion"]["tier"] = "priority"
            elif tamper == "completion_status":
                receipt["completion"]["status"] = "failed"
            elif tamper == "turn_id":
                receipt["completion"].pop("turn_id")
            elif tamper == "thread_id_type":
                receipt["dispatch"]["thread_id"] = receipt["completion"]["thread_id"] = 1
            elif tamper == "turn_request_id_type":
                receipt["dispatch"]["turn_request_id"] = receipt["completion"]["turn_request_id"] = True
            elif tamper == "turn_id_type":
                receipt["completion"]["turn_id"] = 1
            elif tamper == "account_mismatch":
                receipt["completion"]["account_fingerprint"] = "b" * 64
            elif tamper == "account_type":
                receipt["dispatch"]["account_fingerprint"] = receipt["completion"]["account_fingerprint"] = True
            value = None if tamper == "transport_missing" else "{" if tamper == "transport_json" else canonical(receipt).decode()
            db.execute("UPDATE research_review_attempts SET transport_receipt=? WHERE review_id=?", (value, identifier))
    assert review.activation_status(root)["state"] == "held"
    assert review.run_pending(root)["status"] == "review_lane_held"
    assert review.apply_pending(root)["status"] == "review_lane_held"
    assert len(calls) == 1


def test_explicit_hold_prevents_application_of_an_imported_plan(runtime):
    root, _, _ = runtime
    staged = review.stage(root)
    packet = packet_for(root, staged["packet_id"])
    review.import_review(root, packet["packet_id"], canonical(response(packet)))
    review.hold(root, "synthetic explicit review hold")
    assert review.apply_pending(root)["status"] == "review_lane_held"
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT count(*) FROM jobs WHERE state='queued'").fetchone()[0] == 0


def test_expired_reservation_is_reconciled_even_without_pending_request(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    clock[0] += 86401
    negative_event(root, 650)
    identifier = review.stage(root)["packet_id"]
    with closing(review.connect(root)) as db, db:
        db.execute("INSERT INTO research_review_attempts(review_id,started,deadline,outcome,kind) VALUES(?,?,?,'reserved','production')",
                   (identifier, clock[0], clock[0] + 300))
        db.execute("UPDATE research_reviews SET status='attempt_reserved' WHERE id=?", (identifier,))
    clock[0] += 301
    assert review.run_pending(root)["status"] == "no_pending_review"
    with closing(review.connect(root)) as db:
        assert db.execute("SELECT outcome FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()[0] == "interrupted"
        assert db.execute("SELECT status FROM research_reviews WHERE id=?", (identifier,)).fetchone()[0] == "interrupted"
    assert len(calls) == 1
    expect_counts(root, 2, 1, 1, 1)


def test_active_hold_persists_across_worker_pause_resume(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    review.hold(root, "synthetic incident")
    runner.pause(root)
    runner.resume(root)
    clock[0] += 86401
    negative_event(root, 701)
    review.stage(root)
    review.run_pending(root)
    assert review.activation_status(root)["state"] == "held"
    assert len(calls) == 1
    expect_counts(root, 1, 1, 1, 1)


def test_routine_budget_excludes_commissioning_and_does_not_repeat_unchanged_evidence(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    for day in (1, 2, 3, 4):
        clock[0] += 86401
        negative_event(root, 800 + day)
        staged = review.stage(root)
        assert staged.get("packet_id")
        result = review.run_pending(root)
        assert result["status"] == ("reviewed_no_action" if day < 4 else "attempt_budget_exhausted")
        review.run_pending(root)
        assert len(calls) == min(day + 1, 4)
    expect_counts(root, 4, 4, 4, 4)
    assert review.status(root)["model_calls"] == 4
    assert review.purpose_counts(root)["initial_commissioning"]["reservations"] == 1
    assert review.purpose_counts(root)["routine"]["reservations"] == 3


def test_active_model_turn_checks_current_health_before_reserving(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    clock[0] += 86401
    negative_event(root, 901)
    assert review.stage(root).get("packet_id")
    monkeypatch.setattr(health, "probe", lambda *_a, **_kw: {"healthy": False, "reasons": ["postflight_health"]})
    assert review.run_pending(root)["status"] == "operationally_deferred"
    expect_counts(root, 1, 1, 1, 1)
    assert len(calls) == 1


def test_billing_uncertainty_during_active_turn_holds_the_lane_and_keeps_attempt(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    clock[0] += 86401
    negative_event(root, 902)
    review.stage(root)
    valid_transport = review_transport.propose

    def billing_changed(*args, on_dispatch, **kwargs):
        def dispatch_then_fail(receipt):
            on_dispatch(receipt)
            raise review_transport.ReviewTransportHold("available_credits_or_unknown")
        return valid_transport(*args, on_dispatch=dispatch_then_fail, **kwargs)

    monkeypatch.setattr(review_transport, "propose", billing_changed)
    assert review.run_pending(root)["status"] == "rejected"
    assert review.activation_status(root)["state"] == "held"
    expect_counts(root, 2, 2, 1, 1)
    assert review.status(root)["model_calls"] == 2
    review.run_pending(root)
    assert len(calls) == 2


def test_native_failure_retains_allowlisted_diagnostic_without_raw_provider_text(runtime, monkeypatch):
    root, _, _ = runtime
    calls = fake_transport(monkeypatch)
    valid_transport = review_transport.propose
    private_text = "PRIVATE_NATIVE_MESSAGE_TOKEN_TEST_SENTINEL"

    def native_failure(*args, on_dispatch, **kwargs):
        def dispatch_then_fail(receipt):
            on_dispatch(receipt)
            error = review_transport.ReviewTransportHold("native_turn_error")
            error.native_error = {"code": "badRequest", "http_status": None, "will_retry": False}
            error.private_message = private_text
            error.additionalDetails = private_text
            raise error
        return valid_transport(*args, on_dispatch=dispatch_then_fail, **kwargs)

    monkeypatch.setattr(review_transport, "propose", native_failure)
    result = review.commission(root, AUTHORIZATION)
    expected = {"code": "native_turn_error", "subtype": "ReviewTransportHold",
                "hold_required": True, "incident": False,
                "native_error": {"code": "badRequest", "http_status": None, "will_retry": False}}
    assert result["status"] == "rejected"
    assert result["diagnostic"] == expected
    attempt, = table(root, "research_review_attempts")
    assert json.loads(attempt["failure_diagnostic"]) == expected
    assert private_text not in json.dumps(attempt)
    assert private_text not in canonical(result).decode()
    control = review.activation_status(root)
    assert control["state"] == "held"
    assert control["reason"] == "transport_incident:native_turn_error"
    expect_counts(root, 1, 1, 0, 0)
    assert review.commission(root, AUTHORIZATION)["status"] == "pilot_already_consumed"
    assert len(calls) == 1


def test_scheduled_cycle_applies_pilot_plan_and_qualifies_metadata_without_second_turn(runtime, monkeypatch, tmp_path):
    # This old review/admission integration uses disposable real-shaped records
    # and a stub dispatcher. Exercise that layer independently of the new real
    # restart HOLD, whose no-work boundary is covered in test_restart_safety.
    monkeypatch.setattr(runner.restart_safety, "cycle_hold", lambda: None)
    monkeypatch.setattr(runner.restart_safety, "config_hold", lambda _config: None)
    root, clock, candidate = runtime
    predecessor = tmp_path / "predecessor"
    predecessor.mkdir()
    (predecessor / "dispatcher.lock").touch()
    config = read(root / "config.json")
    config["predecessor"] = str(predecessor)
    atomic(root / "config.json", config)
    atomic(root / "model-status.json", {"checked_at": clock[0], "state": "synthetic"})
    monkeypatch.setattr(standing, "check_predecessor", lambda _root: predecessor)
    monkeypatch.setattr(standing, "digest_week", lambda _root: None)
    monkeypatch.setattr(discovery, "discover", lambda *_a, **_kw: {"status": "not_due"})
    monkeypatch.setattr(discovery, "advance", lambda *_a, **_kw: {"status": "synthetic_no_new_sources"})
    calls = fake_transport(monkeypatch)

    def execute_metadata(root, **_kw):
        with closing(ledger.connect(root)) as db:
            job = ledger.claim(db)
        assert job is not None
        spec = json.loads(job["spec"])
        assert spec["action"] == "source_qualification_v1"
        manifest = read(root / "admissions" / (spec["scientific_key"] + ".json"))
        result = qualification.execute_qualification(root, manifest)
        assert result["verified"] is True
        assert result["evidence_decision"]["scientific_suitability"] == "unresolved"
        output = root / "results" / (job["key"] + ".json")
        atomic(output, result)
        with closing(ledger.connect(root)) as db:
            ledger.finish(db, job["key"], "verified", output_hash=digest(output))
        return {"status": "verified", "key": job["key"]}

    monkeypatch.setattr(runner, "dispatch", execute_metadata)
    initial_guard = review.guard(root)
    assert review.commission(root, AUTHORIZATION)["status"] == "accepted_metadata_plan"
    assert review.activate(root, AUTHORIZATION)["status"] == "active"
    assert review.guard(root) == initial_guard
    clock[0] += 900
    cycle = standing.cycle(root, trigger="launchd")
    assert cycle["status"] == "completed", cycle
    assert cycle["trigger"] == "launchd"
    assert cycle["review_admission"]["status"] == "applied"
    job_key = cycle["review_admission"]["selected_admission"]["key"]
    assert cycle["worker"]["key"] == job_key
    assert cycle["model_calls"] == 0
    with closing(discovery.connect(root)) as db:
        row = db.execute("SELECT state,job_key FROM sources WHERE key=?", (candidate,)).fetchone()
        assert tuple(row) == ("qualified_metadata", job_key)
    with closing(ledger.connect(root)) as db:
        assert db.execute("SELECT state,attempts FROM jobs WHERE key=?", (job_key,)).fetchone()[:] == ("verified", 1)
    assert len(calls) == 1
    expect_counts(root, 1, 1, 1, 1)
    assert review.apply_pending(root)["status"] == "no_plan"
    assert table(root, "research_reviews")[0]["status"] == "applied"
