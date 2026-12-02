"""Read-only, bounded, aggregate host probes; no device actions or credentials."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from .common import tree_bytes

MIN_FREE = 30_000_000_000
MAX_DISK = 250_000_000
MAX_RSS = 1_000_000_000


def command(argv):
    return subprocess.run(argv, capture_output=True, text=True, check=True,
                          timeout=10).stdout


def resources(root, group=None):
    pressure = int(command(["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"]))
    match = re.search(r"System-wide memory free percentage:\s*(\d+)%",
                      command(["/usr/bin/memory_pressure", "-Q"]))
    if pressure not in (1, 2, 4) or not match:
        raise ValueError("unrecognised pressure measurement")
    rows = [list(map(int, line.split())) for line in
            command(["/bin/ps", "-axo", "pid=,ppid=,pgid=,rss="]).splitlines()]
    included = {os.getpid()}
    while True:
        more = {pid for pid, parent, pgid, _ in rows if parent in included or (group and pgid == group)}
        if more <= included:
            break
        included |= more
    rss = sum(rss * 1024 for pid, _, _, rss in rows if pid in included)
    return {"free_bytes": shutil.disk_usage(root).free, "pressure": pressure,
            "available_percent": int(match[1]), "rss_bytes": rss,
            "runtime_bytes": tree_bytes(root)}


class MeasurementUnavailable(RuntimeError):
    """Only allowlisted component and exception type; never raw command output."""
    def __init__(self, component, error):
        self.component = component
        self.exception_type = type(error).__name__
        super().__init__(component)


def services():
    component = "home_assistant_http"
    try:
        html = command(["/usr/bin/curl", "--fail", "--silent", "--max-time", "8",
                        "http://homeassistant.local/"])
        component = "home_assistant_vm"
        vm = '"Home Assistant" {bed2196f-e139-45aa-8c78-c5885b358106}' in command([
            "/Applications/VirtualBox.app/Contents/MacOS/VBoxManage", "list", "runningvms"])
        component = "collector"
        log = Path.home() / "Library/Application Support/HomeGreenhouseCollector/collector.log"
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 65536))
            lines = stream.read().decode(errors="replace").splitlines()
        last = None
        for line in lines:
            try:
                item = json.loads(line)
                if isinstance(item, dict) and "status" in item:
                    last = item
            except ValueError:
                pass
        if last is None:
            raise ValueError("collector unavailable")
        age = time.time() - dt.datetime.fromisoformat(last["completedAt"].replace("Z", "+00:00")).timestamp()
        collector_ok = (last.get("status") == "completed" and last.get("queuedBatches", 0) > 0
                        and last.get("deliveredBatches") == last.get("queuedBatches") and 0 <= age <= 180)
        return {"ha_ok": "home-assistant" in html.lower(), "vm_running": vm,
                "ha_sha256": hashlib.sha256(html.encode()).hexdigest(),
                "collector_ok": collector_ok, "collector_age_seconds": round(age, 3)}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise MeasurementUnavailable(component, error) from None


def research_processes():
    # Inspect locally; never persist or export raw arguments (may contain secrets).
    text = command(["/bin/ps", "-axo", "pid=,command="])
    active = []
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or int(parts[0]) == os.getpid():
            continue
        args = parts[1].lower()
        # Exclude shell inspection commands and IDE/editor references.
        executable = Path(args.split()[0]).name
        if not any(executable.startswith(x) for x in ("python", "snakemake", "lean", "lake")):
            continue
        if any(x in args for x in ("a398769", "/mathematics/", "/research/runs/")) and "pdac" not in args:
            active.append({"pid": int(parts[0]), "kind": "other_research"})
    return active


def probe(root, group=None):
    result = {"observed_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "healthy": False}
    component = "resources"
    try:
        result.update(resources(root, group))
        component = "services"
        result.update(services())
        component = "research_processes"
        result["other_research"] = research_processes()
        reasons = []
        if result["free_bytes"] < MIN_FREE: reasons.append("storage_below_30GB")
        if result["runtime_bytes"] >= MAX_DISK: reasons.append("PDAC_disk_budget_250MB")
        if result["rss_bytes"] >= MAX_RSS: reasons.append("PDAC_RSS_1GB")
        if result["pressure"] >= 4 or result["available_percent"] < 35: reasons.append("memory_pressure")
        if not all(result[k] for k in ("ha_ok", "vm_running", "collector_ok")): reasons.append("household_service")
        if result["other_research"]: reasons.append("other_research_active")
        result["reasons"] = reasons
        result["healthy"] = not reasons
    except MeasurementUnavailable as error:
        result["measurement_failure"] = {"component": error.component,
                                         "exception_type": error.exception_type}
        result["reasons"] = ["health_measurement_unavailable"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["measurement_failure"] = {"component": component,
                                         "exception_type": type(error).__name__}
        result["reasons"] = ["health_measurement_unavailable"]
    return result
