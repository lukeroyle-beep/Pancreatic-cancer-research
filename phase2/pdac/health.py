"""Read-only host resource and research checks; no household-service probes."""
import datetime as dt
import os
from pathlib import Path
import re
import shutil
import subprocess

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
        component = "research_processes"
        result["other_research"] = research_processes()
        reasons = []
        if result["free_bytes"] < MIN_FREE: reasons.append("storage_below_30GB")
        if result["runtime_bytes"] >= MAX_DISK: reasons.append("PDAC_disk_budget_250MB")
        if result["rss_bytes"] >= MAX_RSS: reasons.append("PDAC_RSS_1GB")
        if result["pressure"] >= 4 or result["available_percent"] < 35: reasons.append("memory_pressure")
        if result["other_research"]: reasons.append("other_research_active")
        result["reasons"] = reasons
        result["healthy"] = not reasons
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["measurement_failure"] = {"component": component,
                                         "exception_type": type(error).__name__}
        result["reasons"] = ["health_measurement_unavailable"]
    return result
