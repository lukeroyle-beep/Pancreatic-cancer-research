"""Bounded commissioning recovery with copied synthetic custody, never live turns."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
import json
import shutil

import pytest

from pdac import health, review, review_transport, review_upgrade, runner
from pdac.common import atomic, digest, read
from test_review import table
from test_review_activation import AUTHORIZATION, expect_counts, fake_transport, negative_event, runtime

RECOVERY_AUTHORIZATION = "Synthetic explicit recovery authorization; retain failed pilot and allow at most three versioned recovery reservations."
AUTHORITY_ID = "e" * 64


def failed_initial(runtime, monkeypatch):
    root, clock, candidate = runtime
    calls = fake_transport(monkeypatch, failure="after_dispatch")
    assert review.commission(root, AUTHORIZATION)["status"] == "rejected"
    assert len(calls) == 1
    # Model the pre-migration v5 row: added purpose columns were absent and are
    # represented by NULL after schema extension. Its values must stay untouched.
    with closing(review.connect(root)) as db, db:
        db.execute("UPDATE research_review_attempts SET purpose=NULL,authorization_id=NULL")
    return root, clock, candidate


def successor(root, revision, monkeypatch, *, authorization_id=AUTHORITY_ID):
    target = root.parent / ("successor-" + revision)
    shutil.copytree(root, target)
    config = read(target / "config.json")
    config["source_revision"] = revision * 40
    atomic(target / "config.json", config)
    authority = {"authorization_id": authorization_id,
                 "authorization_sha256": sha256(RECOVERY_AUTHORIZATION.encode()).hexdigest(),
                 "maximum_recovery_dispatches": 3,
                 "new_config_sha256": digest(target / "config.json"),
                 "new_source_revision": config["source_revision"]}

    def verified_inheritance(candidate):
        assert candidate == target
        return deepcopy(authority)

    # Migration custody has its own real-file tests. This controller fixture
    # supplies its verified authority seam, without modifying any live runtime.
    monkeypatch.setattr(review_upgrade, "recovery_authority", verified_inheritance)
    return target, authority


def test_explicit_successor_recovery_runs_before_24h_and_preserves_failed_history(runtime, monkeypatch):
    root, clock, _ = failed_initial(runtime, monkeypatch)
    before_attempts = table(root, "research_review_attempts")
    before_reviews = table(root, "research_reviews")
    before_history = table(root, "research_review_control_history")
    recovered, _ = successor(root, "b", monkeypatch)
    clock[0] += 30
    assert review.commission(recovered, RECOVERY_AUTHORIZATION)["status"] == "pilot_already_consumed"
    calls = fake_transport(monkeypatch, initial_counts=review.attempt_counts(recovered))
    result = review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    assert result["status"] == "accepted_metadata_plan"
    assert result["activation"] == "pilot_passed"
    assert table(recovered, "research_review_attempts")[:1] == before_attempts
    assert table(recovered, "research_reviews")[:1] == before_reviews
    assert table(recovered, "research_review_control_history")[:len(before_history)] == before_history
    assert table(root, "research_review_attempts") == before_attempts
    assert table(root, "research_review_control_history") == before_history
    assert result["packet_id"] != before_reviews[0]["id"]
    new_attempt = table(recovered, "research_review_attempts")[-1]
    assert new_attempt["purpose"] == "commissioning_recovery"
    assert new_attempt["authorization_id"] == AUTHORITY_ID
    expect_counts(recovered, 2, 2, 1, 1)
    assert review.purpose_counts(recovered)["initial_commissioning"]["reservations"] == 1
    assert review.purpose_counts(recovered)["commissioning_recovery"]["reservations"] == 1
    assert review.purpose_counts(recovered)["routine"]["reservations"] == 0
    assert review.activate(recovered, RECOVERY_AUTHORIZATION)["status"] == "active"
    clock[0] += 900
    assert review.stage(recovered)["status"] == "unchanged"
    assert review.run_pending(recovered)["status"] == "no_pending_review"
    assert review.apply_pending(recovered)["status"] == "applied"
    review.stage(recovered)
    review.run_pending(recovered)
    assert len(calls) == 1
    expect_counts(recovered, 2, 2, 1, 1)


def test_unchanged_successful_recovery_never_triggers_an_idle_weekly_turn(runtime, monkeypatch):
    root, clock, _ = failed_initial(runtime, monkeypatch)
    recovered, _ = successor(root, "b", monkeypatch)
    calls = fake_transport(monkeypatch, actions=False, initial_counts=review.attempt_counts(recovered))
    review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    review.activate(recovered, RECOVERY_AUTHORIZATION)
    clock[0] += 604801
    assert review.stage(recovered)["status"] == "unchanged"
    assert review.run_pending(recovered)["status"] == "no_pending_review"
    assert len(calls) == 1


def test_three_recovery_reservations_are_global_across_successors_and_not_reset(runtime, monkeypatch):
    root, clock, _ = failed_initial(runtime, monkeypatch)
    for revision in ("b", "c", "d"):
        root, _ = successor(root, revision, monkeypatch)
        clock[0] += 30
        calls = fake_transport(monkeypatch, failure="after_dispatch", initial_counts=review.attempt_counts(root))
        assert review.commission(root, RECOVERY_AUTHORIZATION, recovery=True)["status"] == "rejected"
        with pytest.raises(ValueError, match="inherited commissioning hold|already consumed"):
            review.commission(root, RECOVERY_AUTHORIZATION, recovery=True)
        assert len(calls) == 1
        assert review.activation_status(root)["state"] == "held"
    expect_counts(root, 4, 4, 0, 0)
    assert review.purpose_counts(root)["commissioning_recovery"]["reservations"] == 3
    exhausted, _ = successor(root, "f", monkeypatch)
    monkeypatch.setattr(review_transport, "propose", lambda *_a, **_kw: pytest.fail("exhausted recovery dispatch"))
    with pytest.raises(ValueError, match="allowance exhausted"):
        review.commission(exhausted, RECOVERY_AUTHORIZATION, recovery=True)
    expect_counts(exhausted, 4, 4, 0, 0)
    reset, _ = successor(root, "g", monkeypatch, authorization_id="f" * 64)
    with pytest.raises(ValueError, match="authorization changed"):
        review.commission(reset, RECOVERY_AUTHORIZATION, recovery=True)
    expect_counts(reset, 4, 4, 0, 0)


def test_recovery_startup_failure_consumes_revision_and_is_not_retried(runtime, monkeypatch):
    root, _, _ = failed_initial(runtime, monkeypatch)
    recovered, _ = successor(root, "b", monkeypatch)
    calls = fake_transport(monkeypatch, failure="before_dispatch", initial_counts=review.attempt_counts(recovered))
    assert review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)["status"] == "rejected"
    expect_counts(recovered, 2, 1, 0, 0)
    with pytest.raises(ValueError):
        review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    assert len(calls) == 1


@pytest.mark.parametrize("change", ["authorization", "config", "revision", "limit", "missing_custody"])
def test_recovery_requires_exact_verified_authority_before_reservation(runtime, monkeypatch, change):
    root, _, _ = failed_initial(runtime, monkeypatch)
    recovered, authority = successor(root, "b", monkeypatch)
    if change == "authorization": authority["authorization_sha256"] = "0" * 64
    elif change == "config": authority["new_config_sha256"] = "0" * 64
    elif change == "revision": authority["new_source_revision"] = "0" * 40
    elif change == "limit": authority["maximum_recovery_dispatches"] = 4
    else:
        def invalid(*_a): raise ValueError("failed predecessor custody unverified")
        monkeypatch.setattr(review_upgrade, "recovery_authority", invalid)
    monkeypatch.setattr(review_transport, "propose", lambda *_a, **_kw: pytest.fail("unauthorized recovery dispatch"))
    with pytest.raises(ValueError): review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    expect_counts(recovered, 1, 1, 0, 0)


def test_ordinary_resume_and_new_operator_hold_cannot_release_recovery_lane(runtime, monkeypatch):
    root, _, _ = failed_initial(runtime, monkeypatch)
    recovered, _ = successor(root, "b", monkeypatch)
    runner.pause(recovered)
    runner.resume(recovered)
    assert review.activation_status(recovered)["state"] == "held"
    assert review.run_pending(recovered)["status"] == "review_lane_held"
    review.hold(recovered, "new operator incident is not the inherited commissioning failure")
    with pytest.raises(ValueError, match="unchanged inherited commissioning hold"):
        review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    expect_counts(recovered, 1, 1, 0, 0)


def test_concurrent_hold_during_recovery_preflight_is_not_overwritten(runtime, monkeypatch):
    root, _, _ = failed_initial(runtime, monkeypatch)
    recovered, _ = successor(root, "b", monkeypatch)
    def changed(*_a, **_kw):
        review.hold(recovered, "operator hold during recovery preflight")
        return {"healthy": True, "reasons": []}
    monkeypatch.setattr(health, "probe", changed)
    with pytest.raises(ValueError, match="changed concurrently"):
        review.commission(recovered, RECOVERY_AUTHORIZATION, recovery=True)
    assert review.activation_status(recovered)["state"] == "held"
    expect_counts(recovered, 1, 1, 0, 0)


def test_recovery_staging_label_does_not_exempt_a_routine_turn_from_daily_budget(runtime, monkeypatch):
    root, clock, _ = runtime
    calls = fake_transport(monkeypatch, actions=False)
    review.commission(root, AUTHORIZATION)
    review.activate(root, AUTHORIZATION)
    clock[0] += 86401
    negative_event(root, 991)
    review.stage(root)
    assert review.run_pending(root)["status"] == "reviewed_no_action"
    clock[0] += 1
    negative_event(root, 992)
    review.stage(root, _commissioning_recovery=True)
    assert review.run_pending(root)["status"] == "attempt_budget_exhausted"
    assert len(calls) == 2
    expect_counts(root, 2, 2, 2, 2)
    assert review.purpose_counts(root)["routine"]["reservations"] == 1
