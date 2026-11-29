from io import BytesIO
import urllib.error

import pytest

from pdac import jobs


class Response(BytesIO):
    url = jobs.ARCHIVE_URL


def test_download_size_budget_and_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "ARCHIVE_BYTES", 4)
    monkeypatch.setattr(jobs.urllib.request, "urlopen", lambda *a, **k: Response(b"12345"))
    with pytest.raises(ValueError, match="budget"):
        jobs.acquire(tmp_path)
    assert list((tmp_path / "inputs").iterdir()) == []


def test_checksum_failure_never_promotes_input(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "ARCHIVE_BYTES", 4)
    monkeypatch.setattr(jobs.urllib.request, "urlopen", lambda *a, **k: Response(b"1234"))
    with pytest.raises(ValueError, match="checksum"):
        jobs.acquire(tmp_path)
    assert list((tmp_path / "inputs").iterdir()) == []


def test_transient_acquisition_is_explicit(tmp_path, monkeypatch):
    def unavailable(*a, **k): raise urllib.error.URLError("fixture")
    monkeypatch.setattr(jobs.urllib.request, "urlopen", unavailable)
    with pytest.raises(jobs.Retryable):
        jobs.acquire(tmp_path)
    assert list((tmp_path / "inputs").iterdir()) == []
