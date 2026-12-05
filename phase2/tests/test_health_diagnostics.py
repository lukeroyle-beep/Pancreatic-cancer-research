"""Host safeguards fail closed without coupling dispatch to household services."""
import json
import subprocess

import pytest

from pdac import health


RESOURCES = {
    "free_bytes": 40_000_000_000,
    "runtime_bytes": 1000,
    "rss_bytes": 1000,
    "pressure": 1,
    "available_percent": 50,
}


def test_preflight_and_group_measurements_use_only_host_commands(tmp_path, monkeypatch):
    commands = {
        ("/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"): "1",
        ("/usr/bin/memory_pressure", "-Q"): "System-wide memory free percentage: 50%",
        ("/bin/ps", "-axo", "pid=,ppid=,pgid=,rss="): "123 1 123 100\n456 123 123 200\n789 1 456 300",
        ("/bin/ps", "-axo", "pid=,command="): "123 /bin/python pdac",
    }
    calls = []
    monkeypatch.setattr(health.os, "getpid", lambda: 123)
    monkeypatch.setattr(health, "tree_bytes", lambda root: 1000)
    monkeypatch.setattr(health.shutil, "disk_usage", lambda root: type("Usage", (), {"free": 40_000_000_000})())

    def command(argv):
        calls.append(tuple(argv))
        return commands[tuple(argv)]

    def forbidden(*args, **kwargs):
        raise AssertionError("health checks must not read household logs")

    # resource size is mocked above, so no filesystem file needs to be opened
    monkeypatch.setattr(type(tmp_path), "open", forbidden)
    monkeypatch.setattr(health, "command", command)
    for group, rss in ((None, 300 * 1024), (456, 600 * 1024)):
        result = health.probe(tmp_path, group)
        assert result["healthy"]
        assert result["reasons"] == []
        assert result["rss_bytes"] == rss
        assert not ({"ha_ok", "vm_running", "ha_sha256", "collector_ok", "collector_age_seconds"} & result.keys())
    assert calls == list(commands) * 2


@pytest.mark.parametrize(("overrides", "processes", "reason"), [
    ({"free_bytes": health.MIN_FREE - 1}, [], "storage_below_30GB"),
    ({"runtime_bytes": health.MAX_DISK}, [], "PDAC_disk_budget_250MB"),
    ({"rss_bytes": health.MAX_RSS}, [], "PDAC_RSS_1GB"),
    ({"pressure": 4}, [], "memory_pressure"),
    ({"available_percent": 34}, [], "memory_pressure"),
    ({}, [{"pid": 42, "kind": "other_research"}], "other_research_active"),
])
def test_existing_host_admission_limits(tmp_path, monkeypatch, overrides, processes, reason):
    monkeypatch.setattr(health, "resources", lambda *a: RESOURCES | overrides)
    monkeypatch.setattr(health, "research_processes", lambda: processes)
    result = health.probe(tmp_path)
    assert result["reasons"] == [reason]
    assert not result["healthy"]


@pytest.mark.parametrize("failed", ["resources", "research_processes"])
def test_missing_host_measurement_fails_closed_without_leaking(tmp_path, monkeypatch, failed):
    monkeypatch.setattr(health, "resources", lambda *a: RESOURCES)
    monkeypatch.setattr(health, "research_processes", lambda: [])

    def fail(*args):
        raise subprocess.CalledProcessError(7, ["SECRET_ARGUMENT"], stderr="SECRET_OUTPUT")

    monkeypatch.setattr(health, failed, fail)
    result = health.probe(tmp_path)
    assert not result["healthy"]
    assert result["reasons"] == ["health_measurement_unavailable"]
    assert result["measurement_failure"] == {"component": failed, "exception_type": "CalledProcessError"}
    assert "SECRET" not in json.dumps(result)
