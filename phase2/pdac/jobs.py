"""Finite allowlisted jobs. Inputs are local; only one pinned public acquisition."""
import os
import importlib.util
import math
from pathlib import Path
import time
import urllib.error
import urllib.request

from .common import atomic, digest, read

ARCHIVE_URL = "https://zenodo.org/api/records/20266458/files/Results.csv/content"
ARCHIVE_SHA = "e8d326a068dcebced14ca727869d1323405b37da26020e913b6c4ac0370a14cd"
ARCHIVE_BYTES = 1039675


class Retryable(Exception):
    pass


def acquire(root):
    path = root / "inputs/lockeddesign-1.0.0.csv"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        if path.stat().st_size != ARCHIVE_BYTES or digest(path) != ARCHIVE_SHA:
            raise ValueError("archive checksum")
        return path
    partial = path.with_suffix(".partial")
    try:
        with urllib.request.urlopen(ARCHIVE_URL, timeout=20) as response, partial.open("wb") as out:
            if not response.url.startswith("https://zenodo.org/"):
                raise ValueError("archive origin")
            count = 0
            while block := response.read(65536):
                count += len(block)
                if count > ARCHIVE_BYTES:
                    raise ValueError("download budget")
                out.write(block)
            out.flush()
            os.fsync(out.fileno())
        if partial.stat().st_size != ARCHIVE_BYTES or digest(partial) != ARCHIVE_SHA:
            raise ValueError("archive checksum")
        os.replace(partial, path)
        return path
    except (urllib.error.URLError, TimeoutError) as error:
        raise Retryable("public acquisition unavailable") from error
    finally:
        partial.unlink(missing_ok=True)


def check_parent(root):
    pulse = read(root / "heartbeat.json")
    if time.time() - pulse["time"] > 15:
        raise InterruptedError("dispatcher heartbeat expired")


def perform(root, job, mode):
    action = job["action"]
    key = job["key"]
    if "scientific_key" in job:
        from .admission import load_assignment
        manifest = load_assignment(root, job)
        if manifest["action"] != action or manifest["mode"] != mode:
            raise ValueError("assignment action or mode mismatch")
        if action == "source_qualification_v1":
            from .qualification import execute_qualification
            check_parent(root)
            return execute_qualification(root, manifest)
    if action == "fixture_squares" and mode == "fixture":
        count = job["count"]
        delay = job.get("delay", 0)
        if type(count) is not int or not 1 <= count <= 500 or not 0 <= delay <= 0.2:
            raise ValueError("fixture bounds")
        checkpoint = root / "checkpoints" / (key + ".json")
        state = read(checkpoint) if checkpoint.exists() else {"next": 1, "total": 0}
        n = state["next"] - 1
        if not 0 <= n <= count or state["total"] != n * (n + 1) * (2 * n + 1) // 6:
            raise ValueError("checkpoint control")
        for i in range(state["next"], count + 1):
            check_parent(root)
            state = {"next": i + 1, "total": state["total"] + i * i}
            atomic(checkpoint, state)
            if delay: time.sleep(delay)
        expected = count * (count + 1) * (2 * count + 1) // 6
        if state["total"] != expected or job.get("negative_control", False):
            raise ValueError("deliberate control failure")
        return {"kind": "fixture", "count": count, "sum_of_squares": state["total"], "verified": True}
    if action == "rna":
        from .rna import analyze, independent_check
        path = (root / "snapshot/fixtures/rna.csv") if mode == "fixture" else acquire(root)
        if digest(path) != job["input_sha256"]:
            raise ValueError("input checksum")
        check_parent(root)
        primary = analyze(path, fixture=mode == "fixture", bootstrap_reps=2000)
        independent = independent_check(path, fixture=mode == "fixture")
        if any(primary[name] != independent[name] for name in ("input_sha256", "counts", "paired_table")):
            raise ValueError("independent reader disagreement")
        if independent["successes"] != {m: v["successes"] for m, v in primary["methods"].items()}:
            raise ValueError("independent success counts disagree")
        for name in ("difference_pp_locked_minus_random", "equal_weight_structure_difference_pp"):
            a, b = primary[name], independent[name]
            if (a is None) != (b is None) or (a is not None and not math.isclose(a, b, rel_tol=0, abs_tol=1e-10)):
                raise ValueError("independent weighted effect disagreement")
        historical = None
        if mode == "real":
            definition = importlib.util.spec_from_file_location("historical", root / "snapshot/historical_verify_archived_table.py")
            historical_module = importlib.util.module_from_spec(definition)
            definition.loader.exec_module(historical_module)
            historical = historical_module.inspect(path)
            if historical["rows"] != primary["counts"]["rows"] or historical["paired_target_draws"] != primary["counts"]["pairs"]:
                raise ValueError("historical integrity disagreement")
            atomic(root / "inputs/provenance.json", {
                "url": ARCHIVE_URL, "doi": "10.5281/zenodo.20266458", "sha256": ARCHIVE_SHA,
                "license": "GPL-3.0-or-later", "terms": "https://zenodo.org/records/20266458",
                "scope": "local read-only published synthetic outputs; no redistribution of raw table"})
        return {"kind": mode, "input_sha256": digest(path), "analysis": primary,
                "independent": independent, "historical_integrity": historical,
                "verified": primary["status"] == "verified_aggregate"}
    raise ValueError("unregistered scientific action")
