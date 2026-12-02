"""Private native event labels stay local; fake transports never call a model."""
from hashlib import sha256
import json
import stat

import pytest

from pdac import review, review_transport
from pdac.common import digest, read
from test_review import table
from test_review_activation import AUTHORIZATION, expect_counts, fake_transport, runtime

METHOD = "future/event/PRIVATE_METHOD_SENTINEL/" + "x" * 300
PAYLOAD = "PRIVATE_PAYLOAD_MUST_NEVER_BE_RETAINED"


def unknown_transport(monkeypatch):
    calls = fake_transport(monkeypatch)
    valid = review_transport.propose

    def raise_unknown(*args, on_dispatch, **kwargs):
        def dispatch_then_fail(receipt):
            on_dispatch(receipt)
            review_transport._check_notification({"method": METHOD, "params": {"private_payload": PAYLOAD}})
        return valid(*args, on_dispatch=dispatch_then_fail, **kwargs)

    monkeypatch.setattr(review_transport, "propose", raise_unknown)
    return calls


def assert_primary_failure(root, result):
    assert result["status"] == "rejected"
    assert result["diagnostic"] == {
        "code": "unexpected_notification", "subtype": "ReviewTransportIncident",
        "hold_required": True, "incident": True, "event_method": "unrecognized",
    }
    assert review.activation_status(root)["state"] == "held"
    attempt, = table(root, "research_review_attempts")
    assert attempt["outcome"] == "ReviewTransportIncident"
    assert json.loads(attempt["failure_diagnostic"]) == result["diagnostic"]
    public = json.dumps({"result": result, "attempt": attempt})
    assert "PRIVATE_METHOD_SENTINEL" not in public and PAYLOAD not in public
    expect_counts(root, 1, 1, 0, 0)


def test_unknown_event_label_is_private_bounded_write_once_and_hash_bound(runtime, monkeypatch):
    root, _, _ = runtime
    calls = unknown_transport(monkeypatch)
    result = review.commission(root, AUTHORIZATION)
    assert_primary_failure(root, result)
    identifier = review.activation_status(root)["pilot_id"]
    path = root / "reviews" / identifier / "transport-private.json"
    private = read(path)
    assert set(private) == {"schema_version", "event_method", "method_sha256", "truncated"}
    assert len(private["event_method"]) <= 256
    assert "PRIVATE_METHOD_SENTINEL" in private["event_method"]
    assert private["method_sha256"] == sha256(METHOD.encode()).hexdigest()
    assert private["truncated"] is True
    assert PAYLOAD not in path.read_text()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert result["private_diagnostic_retained"] is True
    assert result["private_diagnostic_sha256"] == digest(path)
    assert review.commission(root, AUTHORIZATION)["status"] == "pilot_already_consumed"
    assert len(calls) == 1


@pytest.mark.parametrize("existing", ["file", "file_symlink", "directory_symlink"])
def test_private_diagnostic_never_overwrites_or_follows_symlinks(runtime, monkeypatch, existing):
    root, _, _ = runtime
    identifier = review.stage(root)["packet_id"]
    folder = root / "reviews" / identifier
    path = folder / "transport-private.json"
    sentinel = b"retained preexisting forensic bytes"
    if existing == "file":
        target = path
        target.write_bytes(sentinel)
        target.chmod(0o600)
    elif existing == "file_symlink":
        target = root.parent / "private-outside.json"
        target.write_bytes(sentinel)
        path.symlink_to(target)
    else:
        outside = root.parent / "private-outside-directory"
        outside.mkdir()
        target = outside / "transport-private.json"
        target.write_bytes(sentinel)
        folder.rename(folder.with_name(identifier + "-retained"))
        folder.symlink_to(outside, target_is_directory=True)
    unknown_transport(monkeypatch)
    result = review.commission(root, AUTHORIZATION)
    assert_primary_failure(root, result)
    assert result["private_diagnostic_retained"] is False
    assert "private_diagnostic_sha256" not in result
    assert target.read_bytes() == sentinel


def test_private_write_failure_does_not_replace_original_rejection_or_hold(runtime, monkeypatch):
    root, _, _ = runtime
    identifier = review.stage(root)["packet_id"]
    original_open = review.os.open

    def denied(path, *args, **kwargs):
        if path == "transport-private.json":
            raise OSError("synthetic private diagnostic storage failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(review.os, "open", denied)
    unknown_transport(monkeypatch)
    result = review.commission(root, AUTHORIZATION)
    assert_primary_failure(root, result)
    assert result["private_diagnostic_retained"] is False
    assert not (root / "reviews" / identifier / "transport-private.json").exists()


def test_private_helper_cannot_accidentally_persist_payload_fields(runtime, monkeypatch):
    root, _, _ = runtime
    unknown_transport(monkeypatch)
    monkeypatch.setattr(review_transport, "private_event_diagnostic", lambda _error: {
        "schema_version": 1, "event_method": METHOD[:256], "method_sha256": sha256(METHOD.encode()).hexdigest(),
        "truncated": True, "payload": PAYLOAD,
    })
    result = review.commission(root, AUTHORIZATION)
    assert_primary_failure(root, result)
    assert result["private_diagnostic_retained"] is False
    identifier = review.activation_status(root)["pilot_id"]
    assert not (root / "reviews" / identifier / "transport-private.json").exists()
