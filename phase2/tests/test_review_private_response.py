"""Returned model bytes are private evidence, never scientific acceptance."""
import base64
from hashlib import sha256
import json
import stat

import pytest

from pdac import review, review_transport
from pdac.common import canonical, digest, read
from test_review import table
from test_review_activation import AUTHORIZATION, expect_counts, fake_transport, runtime

SENTINEL = "PRIVATE_REJECTED_RESPONSE_SENTINEL"


def returned_bytes(monkeypatch, transform):
    calls = fake_transport(monkeypatch)
    valid = review_transport.propose

    def propose(*args, **kwargs):
        raw = valid(*args, **kwargs)
        return transform(raw, args[1])

    monkeypatch.setattr(review_transport, "propose", propose)
    return calls


def private_path(root):
    return root / "reviews" / review.activation_status(root)["pilot_id"] / "response-private.json"


def assert_rejected(root, result, code):
    assert result["status"] == "rejected"
    assert result["diagnostic"]["code"] in (code if isinstance(code, tuple) else (code,))
    assert review.activation_status(root)["state"] == "held"
    expect_counts(root, 1, 1, 1, 0)
    attempt, = table(root, "research_review_attempts")
    assert json.loads(attempt["failure_diagnostic"]) == result["diagnostic"]
    row, = table(root, "research_reviews")
    assert row["response"] is None and row["job_key"] is None
    assert SENTINEL not in json.dumps({"result": result, "attempt": attempt, "review": row})


def test_rejected_bytes_retained_before_validation_with_hash_and_private_mode(runtime, monkeypatch):
    root, _, _ = runtime
    raw = ('{"private":"' + SENTINEL + '"}').encode()
    calls = returned_bytes(monkeypatch, lambda *_: raw)
    validate = review.validate_response

    def check_retained_before_validation(content, packet):
        saved = read(private_path(root))
        assert base64.b64decode(saved["response_base64"], validate=True) == content
        return validate(content, packet)

    monkeypatch.setattr(review, "validate_response", check_retained_before_validation)
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, "review_unexpected_fields")
    path = private_path(root)
    assert read(path) == {
        "schema_version": 1, "encoding": "base64", "response_base64": base64.b64encode(raw).decode(),
        "response_sha256": sha256(raw).hexdigest(), "response_bytes": len(raw),
        "retained_bytes": len(raw), "truncated": False,
    }
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert result["private_response_retained"] is True
    assert result["private_response_sha256"] == digest(path)
    assert result["private_response_truncated"] is False
    assert review.commission(root, AUTHORIZATION)["status"] == "pilot_already_consumed"
    assert len(calls) == 1


@pytest.mark.parametrize("raw,code", [
    (b'{"private":"' + SENTINEL.encode() + b'",', "review_invalid_json"),
    (b'{"a":1,"a":2}', "review_duplicate_json_key"),
    (b'{"a":NaN}', "review_nonfinite_number"),
    (b'\xff', "review_json_encoding_or_nesting"),
    # Decoders may reject nesting or parse it and reject the non-object root.
    (b'[' * 1200 + b']' * 1200, ("review_json_encoding_or_nesting", "review_unexpected_fields")),
    (b'x' * (review.POLICY["maximum_response_bytes"] + 1), "review_response_bounds"),
])
def test_parser_failures_have_fixed_codes_and_exact_private_bytes(runtime, monkeypatch, raw, code):
    root, _, _ = runtime
    returned_bytes(monkeypatch, lambda *_: raw)
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, code)
    saved = read(private_path(root))
    assert base64.b64decode(saved["response_base64"], validate=True) == raw
    assert saved["response_sha256"] == sha256(raw).hexdigest()


def test_oversized_private_output_is_bounded_with_full_hash_and_explicit_truncation(runtime, monkeypatch):
    root, _, _ = runtime
    raw = (SENTINEL.encode() + b'\x00') * 2000
    returned_bytes(monkeypatch, lambda *_: raw)
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, "review_response_bounds")
    saved = read(private_path(root))
    assert saved["truncated"] is True and result["private_response_truncated"] is True
    assert saved["response_bytes"] == len(raw)
    assert saved["retained_bytes"] == review_transport.MAX_OUTPUT_BYTES
    assert base64.b64decode(saved["response_base64"], validate=True) == raw[:review_transport.MAX_OUTPUT_BYTES]
    assert saved["response_sha256"] == sha256(raw).hexdigest()
    assert private_path(root).stat().st_size < 45000


@pytest.mark.parametrize("existing", ["file", "file_symlink", "directory_symlink"])
def test_private_response_never_overwrites_or_follows_symlinks(runtime, monkeypatch, existing):
    root, _, _ = runtime
    identifier = review.stage(root)["packet_id"]
    folder = root / "reviews" / identifier
    path = folder / "response-private.json"
    sentinel = b"original forensic response bytes"
    if existing == "file":
        target = path
        target.write_bytes(sentinel)
    elif existing == "file_symlink":
        target = root.parent / "private-response-outside.json"
        target.write_bytes(sentinel)
        path.symlink_to(target)
    else:
        outside = root.parent / "private-response-outside-directory"
        outside.mkdir()
        target = outside / "response-private.json"
        target.write_bytes(sentinel)
        folder.rename(folder.with_name(identifier + "-retained"))
        folder.symlink_to(outside, target_is_directory=True)
    returned_bytes(monkeypatch, lambda *_: b'{}')
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, "review_unexpected_fields")
    assert result["private_response_retained"] is False
    assert "private_response_sha256" not in result
    assert target.read_bytes() == sentinel


@pytest.mark.parametrize("accepted", [True, False])
def test_private_write_failure_preserves_primary_acceptance_or_rejection(runtime, monkeypatch, accepted):
    root, _, _ = runtime
    original_open = review.os.open

    def denied(path, *args, **kwargs):
        if path == "response-private.json":
            raise OSError("private response storage denied " + SENTINEL)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(review.os, "open", denied)
    returned_bytes(monkeypatch, lambda raw, _: raw if accepted else b'{}')
    result = review.commission(root, AUTHORIZATION)
    assert result["private_response_retained"] is False
    assert not private_path(root).exists()
    if accepted:
        assert result["status"] == "accepted_metadata_plan"
        expect_counts(root, 1, 1, 1, 1)
    else:
        assert_rejected(root, result, "review_unexpected_fields")
    assert SENTINEL not in json.dumps(result)


@pytest.mark.parametrize("mutation,code", [
    ("same_stream_wrong_action_citation", "review_candidate_citation"),
    ("cross_stream_citation", "review_evidence_scope"),
    ("action_disposition", "review_action_disposition"),
    ("none_reason", "review_contradictory_none_reason"),
    ("reserved_question", "review_missing_decision"),
    ("biological_completion", "review_scientific_completion_forbidden"),
    ("uncertainties", "review_missing_uncertainties"),
])
def test_cross_field_scientific_rules_remain_local_and_diagnosable(runtime, monkeypatch, mutation, code):
    root, _, _ = runtime

    def mutate(raw, packet):
        value = json.loads(raw)
        value["synthesis"] = SENTINEL
        candidate = packet["content"]["candidates"][0]
        selected = next(row for row in value["assessments"] if row["stream"] == candidate["stream"])
        if mutation == "same_stream_wrong_action_citation":
            value["next_actions"][0]["evidence_ids"] = selected["evidence_ids"]
        elif mutation == "cross_stream_citation":
            value["next_actions"][0]["evidence_ids"] = next(row["evidence_ids"] for row in value["assessments"] if row["stream"] != candidate["stream"])
        elif mutation == "action_disposition":
            selected["disposition"] = "hold"
        elif mutation == "none_reason":
            value["none_reason"] = "Contradicts an assigned action."
        elif mutation == "reserved_question":
            value["assessments"][0]["disposition"] = "reserved_decision"
        elif mutation == "biological_completion":
            value["assessments"][0]["disposition"] = "complete_existing_scope"
        else:
            value["assessments"][0]["unknowns"] = []
        return canonical(value)

    returned_bytes(monkeypatch, mutate)
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, code)
    saved = read(private_path(root))
    assert SENTINEL.encode() in base64.b64decode(saved["response_base64"], validate=True)


def test_unknown_local_exception_text_never_leaks_into_public_diagnostics(runtime, monkeypatch):
    root, _, _ = runtime
    fake_transport(monkeypatch)

    def unknown(*_args, **_kwargs):
        raise ValueError(SENTINEL)

    monkeypatch.setattr(review, "_accept", unknown)
    result = review.commission(root, AUTHORIZATION)
    assert_rejected(root, result, "validation_failed")
    assert result["private_response_retained"] is True
