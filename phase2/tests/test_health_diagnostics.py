"""Fault injection retains fail-closed checks without leaking command details."""
import datetime as dt
import json
from pathlib import Path
import subprocess

import pytest

from pdac import health


@pytest.mark.parametrize("failed", ["home_assistant_http", "home_assistant_vm", "collector"])
def test_service_measurement_failure_names_component_only(tmp_path, monkeypatch, failed):
    monkeypatch.setattr(health, "resources", lambda *a: {"free_bytes": 40_000_000_000})
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    def command(argv):
        component = "home_assistant_http" if Path(argv[0]).name == "curl" else "home_assistant_vm"
        if component == failed:
            raise subprocess.CalledProcessError(7, ["SECRET_ARGUMENT"], stderr="SECRET_OUTPUT")
        return "home-assistant" if component == "home_assistant_http" else '"Home Assistant" {bed2196f-e139-45aa-8c78-c5885b358106}'
    monkeypatch.setattr(health, "command", command)
    result = health.probe(tmp_path)
    assert not result["healthy"]
    assert result["reasons"] == ["health_measurement_unavailable"]
    assert result["measurement_failure"] == {
        "component": failed,
        "exception_type": "FileNotFoundError" if failed == "collector" else "CalledProcessError",
    }
    assert "SECRET" not in json.dumps(result)


def test_healthy_measurements_still_require_fresh_delivered_collector(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    log = tmp_path / "Library/Application Support/HomeGreenhouseCollector/collector.log"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"status": "completed", "queuedBatches": 1,
                               "deliveredBatches": 0,
                               "completedAt": dt.datetime.now(dt.timezone.utc).isoformat()}))
    monkeypatch.setattr(health, "command", lambda argv: "home-assistant" if Path(argv[0]).name == "curl" else '"Home Assistant" {bed2196f-e139-45aa-8c78-c5885b358106}')
    monkeypatch.setattr(health, "resources", lambda *a: {
        "free_bytes": 40_000_000_000, "runtime_bytes": 1000, "rss_bytes": 1000,
        "pressure": 1, "available_percent": 50,
    })
    monkeypatch.setattr(health, "research_processes", lambda: [])
    result = health.probe(tmp_path)
    assert result["reasons"] == ["household_service"]
    assert not result["healthy"]
    assert "measurement_failure" not in result
