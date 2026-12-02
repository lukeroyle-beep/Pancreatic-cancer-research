"""Fixtures enforce the boundary between metadata and measurement reads."""
import importlib.util
import io
import json
from pathlib import Path
import zipfile

import pytest

spec = importlib.util.spec_from_file_location("prism_metadata", Path(__file__).with_name("inspect_prism_metadata.py"))
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)
UID = "00000000-0000-0000-0000-000000000001"
SHEET = f"data/sheets/{UID}/sheet.json"


def fixture(path, duplicate=False):
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("document.json", json.dumps({"formatVersion": "fixture", "minPrismVersion": "fixture"}))
        archive.writestr(SHEET, json.dumps({"title": "synthetic control",
                        "table": {"uid": UID, "format": "xy", "dataFormat": "y_replicates",
                                  "replicatesCount": 4, "dataSets": ["A", "B"]}}))
        archive.writestr(f"data/tables/{UID}/data.csv", "MUST_NOT_OPEN,99\n")
        archive.writestr("analyses/private/results.json", '{"outcome":"MUST_NOT_OPEN"}')
        archive.writestr("data/sheets/not-an-id/sheet.json", '{"outcome":"MUST_NOT_OPEN"}')
    with zipfile.ZipFile(path, "w") as archive:
        for name in reader.MEMBERS:
            archive.writestr(name, content.getvalue())
        if duplicate:
            with pytest.warns(UserWarning):
                archive.writestr(reader.MEMBERS[0], content.getvalue())


def test_metadata_reads_never_open_outcomes(tmp_path, monkeypatch):
    path = tmp_path / "fixture.zip"
    fixture(path)
    original = zipfile.ZipFile.open
    opened = []
    def guarded(self, name, *args, **kwargs):
        label = name.filename if hasattr(name, "filename") else name
        assert label in reader.MEMBERS or label in ("document.json", SHEET)
        opened.append(label)
        return original(self, name, *args, **kwargs)
    monkeypatch.setattr(zipfile.ZipFile, "open", guarded)
    result = reader.inspect(path)
    assert len(opened) == 9
    assert "MUST_NOT_OPEN" not in json.dumps(result)
    for member in result["members"]:
        assert member["opened_inner_members"] == ["document.json", SHEET]
        assert member["sheets"][0]["replicate_slots"] == 4
        assert member["csv_members_present"] == 1
        assert "biological_replicates" not in member["sheets"][0]


def test_duplicate_and_oversized_archive_rejected(tmp_path, monkeypatch):
    path = tmp_path / "fixture.zip"
    fixture(path, duplicate=True)
    with pytest.raises(ValueError, match="duplicate"):
        reader.inspect(path)
    monkeypatch.setattr(reader, "MAX_ARCHIVE", 1)
    with pytest.raises(ValueError, match="archive exceeds"):
        reader.inspect(path)
