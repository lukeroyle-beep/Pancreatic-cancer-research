"""No model calls, arbitrary commands, source updates or mandate expansion."""
import contextlib
import datetime as dt
import fcntl
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import plistlib
import resource
import shutil
import signal
import subprocess
import sys
import time

from .common import THREADS, atomic, digest, key_for, read
from . import health, ledger, restart_safety
from .jobs import ARCHIVE_SHA

ENV = Path.home() / "Research/environments/phase1"
LOCK = Path.home() / "Research/phase1-validation-20261129/requirements.lock"
LABEL = "uk.lukeroyle.pdac.phase2"
MAX_SECONDS = 300


@contextlib.contextmanager
def exclusive(path):
    with Path(path).open("a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        try:
            yield stream.fileno()
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def initialize(root, source, mode, predecessor=None):
    root, source = Path(root).resolve(), Path(source).resolve()
    if predecessor is not None and mode == "real":
        state = subprocess.run(["git", "status", "--porcelain"], cwd=source,
                               capture_output=True, text=True, check=True).stdout
        if state.strip():
            raise ValueError("real successor requires a clean committed source revision")
    # mkdir is atomic: never adopt or overwrite an existing runtime.
    root.mkdir(parents=True, exist_ok=False)
    snapshot = root / "snapshot"
    shutil.copytree(source, snapshot, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".snakemake", "*.pyc"))
    protocol = source.parent / "research/phase2/pcr005-protocol.md"
    shutil.copyfile(protocol, snapshot / "pcr005-protocol.md")
    shutil.copyfile(source.parent / "research/PCR-005/verify_archived_table.py",
                    snapshot / "historical_verify_archived_table.py")
    for name in ("results", "inputs", "checkpoints", "logs", "health", "batches"):
        (root / name).mkdir()
    files = {str(p.relative_to(snapshot)): digest(p) for p in sorted(snapshot.rglob("*")) if p.is_file()}
    config = {"mode": mode, "snapshot_sha256": files, "python": str(ENV / "bin/python"),
              "python_sha256": digest(ENV / "bin/python"), "requirements_sha256": digest(LOCK),
              "packages": sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions()),
              "python_version": platform.python_version(), "platform": platform.platform(),
              "source_revision": subprocess.run(["git", "rev-parse", "HEAD"], cwd=source,
                                                  capture_output=True, text=True, check=True).stdout.strip(),
              "threads": THREADS, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat()}
    if predecessor is not None:
        config["successor"] = "standing-v1"
        config["launch_protocol"] = "python-entry-v1"
        config["predecessor"] = str(Path(predecessor).resolve())
    atomic(root / "config.json", config)
    atomic(root / "reasoning-handoff.json", {
        "status": "human_scientific_gates_remain", "model_calls": 0,
        "evidence": "research/phase2/scientific-gates.md", "queue": "snapshot/workstreams.json",
        "question": "Which blocked scientific gate has new independently verified evidence?",
        "alternatives": ["retain current blocker", "review a revised protocol against new evidence"],
        "decision_required": "Explicit interactive review; background code cannot alter eligibility or methods."})
    control = "#!" + config["python"] + "\nimport os\nos.execv(" + repr(config["python"]) + ", [" + repr(config["python"]) + ", '-B', " + repr(str(snapshot / "control.py")) + ", '--root', " + repr(str(root)) + "] + __import__('sys').argv[1:])\n"
    (root / "control").write_text(control)
    (root / "control").chmod(0o700)
    db = ledger.connect(root)
    registry = read(snapshot / "workstreams.json")
    # Successor migrations do not reseed any historical job, especially PCR-005.
    for stream in ([] if predecessor is not None else registry["workstreams"]):
        sid = stream["id"]
        spec = {"stream": sid, "protocol": "phase2-r1:" + digest(snapshot / "pcr005-protocol.md"),
                "priority": 0 if sid in ("PCR-001", "PCR-005") else 10,
                "action": "rna" if sid == "PCR-005" else "scientific_gate",
                "input_sha256": (digest(snapshot / "fixtures/rna.csv") if mode == "fixture" else ARCHIVE_SHA) if sid == "PCR-005" else key_for(stream),
                "source_manifest_sha256": key_for(files)}
        ledger.add(db, spec, state="queued" if sid == "PCR-005" else "blocked",
                   reason=None if sid == "PCR-005" else stream["scientific_gate"])
    ledger.setting(db, "paused", "1")
    ledger.setting(db, "pause_reason", "usage_pause_until_explicit_release")
    ledger.setting(db, "released", "0")
    db.close()
    if predecessor is not None:
        from .standing import initialize_programme
        initialize_programme(root, Path(predecessor).resolve())
    return status(root)


def verify_snapshot(root, require_execution=False):
    config = read(root / "config.json")
    if (require_execution and config["mode"] == "real" and
        Path(__file__).resolve() != root / "snapshot/pdac/runner.py"):
        raise ValueError("real operations require frozen execution identity")
    actual = {str(p.relative_to(root / "snapshot")): digest(p)
              for p in (root / "snapshot").rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    if actual != config["snapshot_sha256"]:
        raise ValueError("frozen source changed")
    if digest(config["python"]) != config["python_sha256"] or digest(LOCK) != config["requirements_sha256"]:
        raise ValueError("validated environment changed")
    installed = sorted([d.metadata["Name"], d.version] for d in importlib.metadata.distributions())
    if installed != config["packages"]:
        raise ValueError("package inventory changed")
    return config


def status(root):
    config = read(root / "config.json")
    db = ledger.connect(root)
    result = {"mode": config["mode"], "paused": ledger.setting(db, "paused") != "0",
              "released": ledger.setting(db, "released") == "1", "pause_reason": ledger.setting(db, "pause_reason"),
              "pilot_verified": ledger.setting(db, "pilot_verified") == "1",
              "jobs": [dict(r) for r in db.execute("SELECT key,stream,protocol,state,attempts,reason,output_hash FROM jobs ORDER BY priority,stream")],
              "worker_seconds": db.execute("SELECT COALESCE(SUM(elapsed),0) FROM attempts").fetchone()[0],
              "additional_spend_gbp": 0, "unattended_model_calls": 0}
    db.close()
    from .review import attempt_counts
    counts = attempt_counts(root)
    result["unattended_model_calls"] = counts["dispatch_attempts"]
    result["review_attempt_counts"] = counts
    durable_paused, durable_reason = result["paused"], result["pause_reason"]
    from .commissioning import blocked_reason
    hold = blocked_reason(root)
    if hold:
        result.update(paused=True, pause_reason=hold)
    restart_hold = restart_safety.config_hold(config)
    if restart_hold:
        result.update(paused=True, ledger_paused=durable_paused,
                      durable_pause_reason=durable_reason,
                      restart_safety_hold=restart_hold["reason"])
        if not result["pause_reason"]:
            result["pause_reason"] = restart_hold["reason"]
    return result


def pause(root, reason="operator_pause"):
    db = ledger.connect(root)
    if (root / "snapshot/review-policy.json").is_file():
        with db:
            db.execute("INSERT INTO settings VALUES('review_pause_generation','1') ON CONFLICT(key) DO UPDATE SET value=CAST(CAST(value AS INTEGER)+1 AS TEXT)")
    ledger.setting(db, "paused", "1")
    ledger.setting(db, "pause_reason", reason)
    db.close()


def resume(root, release=None):
    from .commissioning import blocked_reason
    if blocked_reason(root):
        raise ValueError("commissioning hold requires separate review; ordinary resume is blocked")
    config = verify_snapshot(root, require_execution=True)
    db = ledger.connect(root)
    if config["mode"] == "real" and ledger.setting(db, "released") != "1":
        if not release or len(release.strip()) < 10:
            db.close()
            raise ValueError("explicit Luke pause-release attestation required; date alone never releases")
        ledger.setting(db, "released", "1")
        atomic(root / "pause-release.json", {"attestation": release, "utc": dt.datetime.now(dt.timezone.utc).isoformat()})
    ledger.setting(db, "paused", "0")
    ledger.setting(db, "pause_reason", "")
    db.close()


def terminate(child):
    # Popen uses start_new_session=True: the owned group can outlive its leader.
    # Reaping that leader is not evidence that all descendants have stopped.
    def group_exists():
        child.poll()  # Reap our leader, so it cannot keep an otherwise empty group.
        try:
            os.killpg(child.pid, 0)
            return True
        except ProcessLookupError:
            return False

    def send(sig):
        try:
            os.killpg(child.pid, sig)
        except ProcessLookupError:
            pass  # The last process may exit between the probe and signal.

    def wait_group(seconds):
        deadline = time.monotonic() + seconds
        while group_exists():
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
        return True

    if group_exists():
        send(signal.SIGTERM)
        if not wait_group(5):
            send(signal.SIGKILL)
            if not wait_group(5):
                raise subprocess.TimeoutExpired("owned_process_group_cleanup", 10)
    child.wait(timeout=5)


def dispatch(root, extra_fds=()):
    root = Path(root).resolve()
    hold = restart_safety.admission_hold(root)
    if hold:
        return hold
    with exclusive(root / "dispatcher.lock") as lock_fd:
        if lock_fd is None:
            return {"status": "busy"}
        config = verify_snapshot(root, require_execution=True)
        hold = restart_safety.config_hold(config)
        if hold:
            return hold
        from .commissioning import blocked_reason
        if blocked_reason(root):
            return {"status": "paused", "reason": blocked_reason(root)}
        db = ledger.connect(root)
        try:
            if ledger.setting(db, "paused") != "0":
                return {"status": "paused"}
            if config["mode"] == "real" and ledger.setting(db, "released") != "1":
                raise ValueError("real pause unreleased")
            ledger.recover(db)
            for completed in db.execute("SELECT key,output_hash FROM jobs WHERE state='verified'").fetchall():
                output = root / "results" / (completed["key"] + ".json")
                if not output.is_file() or digest(output) != completed["output_hash"]:
                    ledger.finish(db, completed["key"], "blocked", "durable_output_integrity")
                    ledger.setting(db, "pilot_verified", "0")
            if not db.execute("SELECT 1 FROM jobs WHERE state='queued' AND attempts<max_attempts").fetchone():
                return {"status": "idle"}
            # Real admission is held above. This fixture exclusion is not priority.
            math_root = Path.home() / "Research/runs/a398769" if config["mode"] == "real" else root / "fixture-mathematics"
            if math_root.exists() or config.get("mathematics_lock_identity") is not None:
                with contextlib.ExitStack() as peers:
                    try:
                        math_fd = peers.enter_context(restart_safety.existing_peer_lock(
                            math_root / "dispatcher.lock", config.get("mathematics_lock_identity")))
                    except (OSError, ValueError):
                        pause(root, "mathematics_coordination_unverified")
                        return {"status": "deferred"}
                    if math_fd is None:
                        return {"status": "other_research_busy"}
                    return run_claim(root, config, db, [lock_fd, math_fd, *extra_fds])
            return run_claim(root, config, db, [lock_fd, *extra_fds])
        finally:
            db.close()


def run_claim(root, config, db, inherited_fds):
    from .commissioning import metadata_claim_only
    expected_key = metadata_claim_only(root, db)
    pre = health.probe(root)
    atomic(root / "health/latest-pre.json", pre)
    if not pre["healthy"]:
        pause(root, "preflight_health")
        return {"status": "deferred", "reasons": pre["reasons"]}
    row = ledger.claim(db, expected_key=expected_key)
    if row is None:
        return {"status": "idle"}
    key = row["key"]
    spec = json.loads(row["spec"])
    if key_for(spec) != key:
        ledger.finish(db, key, "blocked", "specification_hash")
        return {"status": "blocked"}
    spec["key"] = key
    atomic(root / "active.json", spec)
    atomic(root / "heartbeat.json", {"time": time.time()})
    output = root / "results" / (key + ".json")
    # An orphaned complete result is independently regenerated from its checkpoint;
    # never promote an unverified partial after an interruption.
    output.unlink(missing_ok=True)
    (root / "failure.json").unlink(missing_ok=True)
    attempt = row["attempts"] + 1
    log_path = root / "logs" / (key + f"-{attempt}.log")
    env = dict(os.environ, **THREADS, PYTHONDONTWRITEBYTECODE="1")
    argv = [str(ENV / "bin/snakemake"), "--snakefile", str(root / "snapshot/Snakefile"),
            "--directory", str(root), "--cores", "2", "--scheduler", "greedy",
            "--nolock", "--rerun-incomplete", "--config", "runtime=" + str(root), "job_key=" + key]
    started = time.monotonic()
    cpu_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    peak_rss = pre.get("rss_bytes", 0)
    min_free = pre.get("free_bytes", 0)
    child = None
    interrupted = None
    old_handler = signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(InterruptedError()))
    try:
        with log_path.open("wb") as log:
            child = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, env=env,
                                     start_new_session=True, pass_fds=tuple(inherited_fds))
            next_service = time.monotonic() + 30
            while child.poll() is None:
                atomic(root / "heartbeat.json", {"time": time.time()})
                if ledger.setting(db, "paused") != "0":
                    interrupted = "operator_pause"
                    break
                if time.monotonic() - started > MAX_SECONDS or log_path.stat().st_size > 2_000_000:
                    interrupted = "batch_budget"
                    break
                sample = health.resources(root, child.pid)
                peak_rss = max(peak_rss, sample["rss_bytes"])
                min_free = min(min_free or sample["free_bytes"], sample["free_bytes"])
                if (sample["pressure"] >= 4 or sample["available_percent"] < 35 or
                    sample["free_bytes"] < health.MIN_FREE or sample["rss_bytes"] >= health.MAX_RSS or
                    sample["runtime_bytes"] >= health.MAX_DISK):
                    interrupted = "resource_pressure"
                    break
                if time.monotonic() >= next_service:
                    during = health.probe(root, child.pid)
                    atomic(root / "health/latest-during.json", during)
                    if not during["healthy"]:
                        interrupted = "service_or_host_health"
                        break
                    next_service = time.monotonic() + 30
                time.sleep(1)
    except (KeyboardInterrupt, InterruptedError):
        interrupted = "interrupted"
    except (OSError, ValueError, subprocess.SubprocessError):
        interrupted = "runtime_or_health_measurement_error"
    finally:
        try:
            if child is not None:
                terminate(child)
        except (OSError, subprocess.SubprocessError):
            interrupted = "process_group_cleanup_failed"
        finally:
            signal.signal(signal.SIGTERM, old_handler)
    post = health.probe(root)
    atomic(root / "health/latest-post.json", post)
    atomic(root / "health" / (key + f"-{attempt}.json"), {"pre": pre, "post": post})
    if interrupted:
        ledger.finish(db, key, "queued" if attempt < row["max_attempts"] else "blocked", interrupted)
        pause(root, interrupted)
    elif child is not None and child.returncode == 0 and output.is_file() and read(output).get("verified") is True:
        ledger.finish(db, key, "verified", output_hash=digest(output))
        if post["healthy"]:
            ledger.setting(db, "pilot_verified", "1")
    else:
        failure = read(root / "failure.json") if (root / "failure.json").exists() else {}
        retry = failure.get("retryable") is True and attempt < row["max_attempts"]
        ledger.finish(db, key, "queued" if retry else "blocked", failure.get("class", "workflow_or_verification_failure"))
        if not retry:
            atomic(root / "reasoning-handoff.json", {
                "question": "Why did the locked job fail its processing or independent verification control?",
                "evidence": {"job_key": key, "input_sha256": spec["input_sha256"], "failure_class": failure.get("class", "workflow_failure")},
                "alternatives": ["corrupt or incomplete input", "implementation defect", "source endpoint ambiguity"],
                "decision_required": "Inspect evidence interactively; retain failure, revise code/protocol only with recorded review.",
                "other_eligible_jobs_continue": True, "model_calls": 0})
    if not post["healthy"]:
        pause(root, "postflight_health")
        ledger.setting(db, "pilot_verified", "0")
    cpu_after = resource.getrusage(resource.RUSAGE_CHILDREN)
    atomic(root / "batches" / (key + f"-{attempt}.json"), {
        "mode": config["mode"], "key": key, "attempt": attempt,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "child_cpu_seconds": round(cpu_after.ru_utime + cpu_after.ru_stime - cpu_before.ru_utime - cpu_before.ru_stime, 3),
        "peak_sampled_rss_bytes": peak_rss, "minimum_sampled_free_bytes": min_free,
        "runtime_bytes_before": pre.get("runtime_bytes"), "runtime_bytes_after": post.get("runtime_bytes"),
        "pre_health_passed": pre["healthy"], "post_health_passed": post["healthy"],
        "model_calls": 0, "additional_spend_gbp": 0, "protocol": row["protocol"],
        "configuration_sha256": digest(root / "config.json")})
    return {"status": db.execute("SELECT state FROM jobs WHERE key=?", (key,)).fetchone()[0],
            "key": key, "elapsed_seconds": round(time.monotonic() - started, 3), "post_health": post["healthy"]}


def install_launchd(root):
    config = verify_snapshot(root, require_execution=True)
    state = status(root)
    if config["mode"] != "real" or state["paused"] or not state["released"] or not state["pilot_verified"]:
        raise ValueError("real pilot and explicit release required before launchd")
    certified = [j for j in state["jobs"] if j["state"] == "verified" and j["stream"] == "PCR-005"]
    if not certified:
        raise ValueError("current verified real pilot required")
    for job in certified:
        output = root / "results" / (job["key"] + ".json")
        if not output.is_file() or digest(output) != job["output_hash"] or read(output).get("kind") != "real":
            raise ValueError("real pilot output integrity required")
    if not health.probe(root)["healthy"]:
        raise ValueError("host health gate")
    path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if path.exists():
        raise ValueError("existing service preserved")
    plist = {"Label": LABEL, "ProgramArguments": [str(root / "control"), "dispatch"],
             "WorkingDirectory": str(root), "StartInterval": 900, "RunAtLoad": False,
             "ProcessType": "Background", "Nice": 10, "EnvironmentVariables": THREADS,
             "StandardOutPath": "/dev/null", "StandardErrorPath": "/dev/null"}
    with path.open("xb") as stream:
        plistlib.dump(plist, stream)
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(path)], check=True)


def uninstall_launchd(root):
    pause(root)
    path = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    if path.exists():
        with path.open("rb") as stream:
            data = plistlib.load(stream)
        if data.get("ProgramArguments") != [str(root / "control"), "dispatch"]:
            raise ValueError("service belongs to another runtime")
        result = subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True)
        check = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True, text=True)
        if check.returncode == 0 or (result.returncode != 0 and "Could not find service" not in check.stderr):
            raise RuntimeError("service removal not verified; plist retained")
        path.unlink()
