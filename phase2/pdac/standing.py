"""Versioned successor orchestration, schedule ownership, status and rollback."""
from contextlib import closing, contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import time
from zoneinfo import ZoneInfo

from . import admission, discovery, health, ledger, model_guard, review, runner
from .common import THREADS, atomic, digest, key_for, read

LABEL = "uk.lukeroyle.pdac.standing.v1"
INTERVAL = 900


def predecessor_snapshot(old, cfg):
    actual = {str(path.relative_to(old / "snapshot")): digest(path)
              for path in (old / "snapshot").rglob("*")
              if path.is_file() and "__pycache__" not in path.parts}
    if not actual or actual != cfg["snapshot_sha256"]:
        raise ValueError("predecessor source integrity")


def predecessor_jobs(old):
    with closing(sqlite3.connect((old / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        jobs = []
        for row in db.execute("SELECT key,stream,state,attempts,output_hash,spec FROM jobs ORDER BY key"):
            job = dict(row)
            spec = json.loads(job.pop("spec"))
            spec_hash = key_for(spec)
            if spec_hash != job["key"] or spec["stream"] != job["stream"]:
                raise ValueError("predecessor specification integrity")
            job.update(action=spec["action"], input_sha256=spec["input_sha256"], spec_sha256=spec_hash)
            if "scientific_key" in spec:
                job["scientific_key"] = spec["scientific_key"]
            if job["state"] in ("queued", "running"):
                raise ValueError("predecessor unfinished executable job requires explicit migration")
            if job["state"] == "verified":
                output = old / "results" / (job["key"] + ".json")
                if digest(output) != job["output_hash"]:
                    raise ValueError("predecessor output integrity")
            jobs.append(job)
    return jobs


def initialize_programme(root, predecessor):
    """Import history as evidence only. Never open the old ledger for writing."""
    if not (predecessor / "dispatcher.lock").is_file():
        raise ValueError("predecessor dispatcher lock unavailable")
    with runner.exclusive(predecessor / "dispatcher.lock") as fd:
        if fd is None:
            raise ValueError("predecessor dispatcher busy")
        config_path = predecessor / "config.json"
        cfg = read(config_path)
        predecessor_snapshot(predecessor, cfg)
        jobs = predecessor_jobs(predecessor)
        history = {"root": str(predecessor), "source_revision": cfg["source_revision"],
                   "config_sha256": digest(config_path), "jobs": jobs,
                   "import_kind": "read_only_history_no_job_rows"}
        atomic(root / "predecessor.json", history)
    config = read(root / "config.json")
    config["predecessor_sha256"] = digest(root / "predecessor.json")
    atomic(root / "config.json", config)
    discovery.seed(root)
    initial_model = review.model_status(root) if (root / "snapshot/review-policy.json").is_file() else {
        "state": model_guard.PRODUCTION_STATE, "model": model_guard.MODEL,
        "effort": "medium", "tier": "standard", "model_calls": 0, "telemetry": "not_yet_observed"}
    atomic(root / "model-status.json", initial_model)


def check_predecessor(root):
    config = read(root / "config.json")
    if digest(root / "predecessor.json") != config["predecessor_sha256"]:
        raise ValueError("predecessor evidence changed")
    history = read(root / "predecessor.json")
    old = Path(config["predecessor"])
    if old != Path(history["root"]) or digest(old / "config.json") != history["config_sha256"]:
        raise ValueError("predecessor configuration changed")
    predecessor_snapshot(old, read(old / "config.json"))
    if predecessor_jobs(old) != history["jobs"]:
        raise ValueError("predecessor ledger membership or state changed")
    return old


def current_output(root, key, expected_hash):
    try:
        output = root / "results" / (key + ".json")
        return digest(output) == expected_hash and read(output).get("verified") is True
    except (OSError, ValueError, AttributeError):
        return False


def sync_results(root):
    with closing(discovery.connect(root)) as db, closing(ledger.connect(root)) as jobs, db:
        candidates = db.execute("SELECT key,job_key,state FROM sources WHERE state IN ('admitted','qualified_metadata')")
        for source in candidates.fetchall():
            job = jobs.execute("SELECT state,reason,output_hash FROM jobs WHERE key=?", (source["job_key"],)).fetchone()
            if job and job["state"] == "verified" and current_output(root, source["job_key"], job["output_hash"]):
                state, blocker = "qualified_metadata", "scientific_suitability_not_established"
            elif job and job["state"] == "blocked":
                state, blocker = "blocked", job["reason"]
            elif not job or job["state"] == "verified" or source["state"] == "qualified_metadata":
                state, blocker = "blocked", "current_qualification_custody_unverified"
            else:
                continue
            db.execute("UPDATE sources SET state=?,blocker=?,next_action=? WHERE key=?",
                       (state, blocker, "Revisit when metadata, methods or source files change; independent analysis gates remain",
                        source["key"]))


def recover_cycles(root, revision):
    """Reconcile an atomic receipt, or record an abandoned cycle as interrupted."""
    recovered = []
    with closing(discovery.connect(root)) as db, db:
        rows = db.execute("SELECT id,started,trigger FROM cycles WHERE finished IS NULL ORDER BY id").fetchall()
        for row in rows:
            path = root / "cycles" / (str(row["id"]) + ".json")
            try:
                receipt = read(path)
                if (not isinstance(receipt, dict) or receipt.get("cycle_id") != row["id"]
                        or receipt.get("trigger") != row["trigger"] or receipt.get("source_revision") != revision
                        or type(receipt.get("finished")) not in (int, float)
                        or not row["started"] <= receipt["finished"] <= time.time()
                        or receipt.get("status") not in {"completed", "partial", "operational_fault", "operationally_deferred"}):
                    raise ValueError("receipt does not match cycle")
            except (OSError, ValueError):
                receipt = {"cycle_id": row["id"], "trigger": row["trigger"], "started": row["started"],
                           "finished": time.time(), "source_revision": revision,
                           "status": "interrupted", "reason": "no_verified_terminal_receipt",
                           "model_calls": 0, "additional_spend_gbp": 0}
                # Preserve any suspect receipt for inspection.
                atomic(path.with_suffix(".interrupted.json") if path.exists() else path, receipt)
                db.execute("INSERT INTO faults(observed,component,reason) VALUES(?,?,?)",
                           (receipt["finished"], "cycle", receipt["reason"]))
            db.execute("UPDATE cycles SET finished=?,receipt=? WHERE id=?",
                       (receipt["finished"], json.dumps(receipt), row["id"]))
            recovered.append(row["id"])
    return recovered


def review_step(root, operation):
    """Optional review failures cannot starve eligible deterministic work."""
    try:
        return operation(root)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.DatabaseError) as error:
        return {"status": "review_fault", "reason": type(error).__name__, "model_calls": 0}


def cycle(root, trigger="manual", force_discovery=False):
    hold = runner.restart_safety.admission_hold(root)
    if hold:
        return hold
    with runner.exclusive(root / "cycle.lock") as fd:
        if fd is None: return {"status": "busy"}
        return _cycle_locked(root, fd, trigger, force_discovery)


def _cycle_locked(root, fd, trigger="manual", force_discovery=False):
    """Internal cycle body; caller must retain the existing cycle exclusion."""
    hold = runner.restart_safety.admission_hold(root)
    if hold:
        return hold
    from .commissioning import blocked_reason
    if blocked_reason(root):
        return {"status": "paused", "reason": blocked_reason(root)}
    config = runner.verify_snapshot(root, require_execution=True)
    hold = runner.restart_safety.config_hold(config)
    if hold:
        return hold
    recovered_cycles = recover_cycles(root, config["source_revision"])
    state = runner.status(root)
    if state["paused"]: return {"status": "paused", "recovered_cycles": recovered_cycles}
    old = Path(config["predecessor"])
    if not (old / "dispatcher.lock").is_file():
        raise ValueError("predecessor dispatcher lock unavailable")
    # Shared exclusion with the known-good worker during pilot and rollback.
    with runner.exclusive(old / "dispatcher.lock") as old_fd:
        if old_fd is None: return {"status": "predecessor_busy"}
        check_predecessor(root)
        pre = health.probe(root)
        atomic(root / "health/latest-cycle.json", pre)
        if not pre["healthy"]:
            db = discovery.connect(root)
            with db: db.execute("INSERT INTO faults(observed,component,reason) VALUES(?,?,?)", (time.time(), "host_health", ",".join(pre["reasons"])))
            db.close()
            return {"status": "operationally_deferred", "reasons": pre["reasons"]}
        db = discovery.connect(root)
        with db:
            identifier = db.execute("INSERT INTO cycles(started,trigger) VALUES(?,?)", (time.time(), trigger)).lastrowid
        db.close()
        receipt = {"cycle_id": identifier, "trigger": trigger, "started": time.time(),
                   "source_revision": config["source_revision"], "model_calls": 0,
                   "additional_spend_gbp": 0, "recovered_cycles": recovered_cycles}
        review_calls_before = review.attempt_counts(root)["dispatch_attempts"]
        try:
            receipt["recovery"] = admission.recover_admissions(root)
            receipt["review_admission"] = review_step(root, review.apply_pending)
            receipt["discovery"] = discovery.discover(root, force=force_discovery)
            receipt["advancement"] = discovery.advance(root)
            receipt["worker"] = runner.dispatch(root, extra_fds=(old_fd, fd))
            sync_results(root)
            receipt["research_review"] = review_step(root, review.stage)
            receipt["review_reasoning"] = review_step(root, review.run_pending)
            previous = read(root / "model-status.json")
            if review.policy(root) is not None:
                atomic(root / "model-status.json", review.model_status(root))
            elif time.time() - previous.get("checked_at", previous.get("observed_at", 0)) >= discovery.DAY:
                model = model_guard.refresh(root)
                model["checked_at"] = time.time()
                atomic(root / "model-status.json", model)
            discovery_state = receipt["discovery"]["status"]
            worker_state = receipt["worker"]["status"]
            if receipt["worker"].get("post_health") is False:
                receipt.update(status="operationally_deferred", reason="postflight_health")
            elif worker_state in {"paused", "deferred", "other_research_busy", "busy"}:
                receipt.update(status="operationally_deferred", reason=worker_state)
            elif discovery_state in {"unavailable", "partial", "partial_failure", "operationally_deferred"}:
                receipt.update(status="partial", reason=discovery_state)
            else:
                receipt["status"] = "completed"
        except Exception as error:
            receipt.update(status="operational_fault", reason=type(error).__name__)
            db = discovery.connect(root)
            with db: db.execute("INSERT INTO faults(observed,component,reason) VALUES(?,?,?)", (time.time(), "cycle", type(error).__name__))
            db.close()
        receipt["finished"] = time.time()
        receipt["model_calls"] = review.attempt_counts(root)["dispatch_attempts"] - review_calls_before
        receipt["model_call_semantics"] = "durable attempted turn dispatches, including ambiguous and failed requests"
        atomic(root / "cycles" / (str(identifier) + ".json"), receipt)
        db = discovery.connect(root)
        with db: db.execute("UPDATE cycles SET finished=?,receipt=? WHERE id=?", (receipt["finished"], json.dumps(receipt), identifier))
        db.close()
        digest_week(root)
        return receipt

def uk_time(timestamp):
    if not timestamp: return None
    return dt.datetime.fromtimestamp(float(timestamp), ZoneInfo("Europe/London")).isoformat()


def status(root):
    state = runner.status(root)
    db = discovery.connect(root)
    last, due = discovery.setting(db, "last_successful_discovery"), discovery.setting(db, "next_discovery")
    counts = dict(db.execute("SELECT state,count(*) FROM sources GROUP BY state").fetchall())
    jobs = ledger.connect(root)
    completed = jobs.execute("SELECT key,spec,output_hash FROM jobs WHERE state='verified'").fetchall()
    current_jobs = {job["key"]: json.loads(job["spec"])["action"] for job in completed
                    if current_output(root, job["key"], job["output_hash"])}
    kinds = list(current_jobs.values())
    lost_custody = sum(source["job_key"] not in current_jobs for source in db.execute(
        "SELECT job_key FROM sources WHERE state='qualified_metadata'"
    ))
    if lost_custody:
        counts["qualified_metadata"] -= lost_custody
        counts["custody_unverified"] = lost_custody
    mode = read(root / "config.json")["mode"]
    state.update(
        installed_revision=read(root / "config.json")["source_revision"],
        successor="standing-v1", last_successful_discovery_uk=uk_time(last), next_scan_due_uk=uk_time(due),
        schedule_interval_seconds=INTERVAL, schedule_dependency="logged-in awake Mac; next timer invocation may be delayed by sleep",
        model=review.model_status(root) if review.policy(root) is not None else read(root / "model-status.json"),
        research_review=review_step(root, review.status),
        last_discovery_attempt=(read(root / "discovery/latest.json").get("status")
                                if (root / "discovery/latest.json").is_file() else None),
        counts={"sources": sum(counts.values()), "new_leads": db.execute("SELECT count(*) FROM sources WHERE state='investigate'").fetchone()[0], "by_source_state": counts,
                "admissions": jobs.execute("SELECT count(*) FROM jobs").fetchone()[0], "metadata_qualifications_completed": kinds.count("source_qualification_v1") if mode == "real" else 0,
                "scientific_analyses_completed": sum(k != "source_qualification_v1" for k in kinds) if mode == "real" else 0,
                "fixture_completions": len(kinds) if mode == "fixture" else 0,
                "scientific_blockers": db.execute("SELECT count(*) FROM streams WHERE blocker IS NOT NULL AND blocker!='complete'").fetchone()[0],
                "operational_faults": db.execute("SELECT count(*) FROM faults").fetchone()[0],
                "scheduled_cycles_completed": db.execute("SELECT count(*) FROM cycles WHERE trigger='launchd' AND json_extract(receipt,'$.status')='completed'").fetchone()[0],
                "scheduled_cycles_partial_or_deferred": db.execute("SELECT count(*) FROM cycles WHERE trigger='launchd' AND json_extract(receipt,'$.status') IN ('partial','operationally_deferred')").fetchone()[0],
                "interrupted_cycles": db.execute("SELECT count(*) FROM cycles WHERE json_extract(receipt,'$.status')='interrupted'").fetchone()[0]},
        streams=[dict(r) for r in db.execute("SELECT * FROM streams ORDER BY id")],
        decisions=[dict(r) for r in db.execute("SELECT * FROM decisions ORDER BY priority,stream")],
        source_coverage=[dict(r) for r in db.execute("SELECT stream,lane,window_start,cutoff,coverage,hits,last_success FROM searches ORDER BY stream,lane")],
        predecessor=read(root / "predecessor.json"),
        next_autonomous_action="paused by operator" if state["paused"] else "At the next 15-minute cycle, verify/execute the next locked eligible job or qualify an unresolved lead; daily metadata discovery reopens changed evidence only",
        real_analysis_acceptance="outstanding_no_new_scientific_input_qualified",
    )
    jobs.close(); db.close()
    return state


def digest_week(root):
    state = status(root)
    iso = dt.datetime.now(dt.timezone.utc).isocalendar()
    weekly = {"week": f"{iso.year}-W{iso.week:02}", "observed_uk": uk_time(time.time()), "counts": state["counts"], "streams": state["streams"], "decisions": state["decisions"], "last_discovery": state["last_successful_discovery_uk"], "next_action": state["next_autonomous_action"], "model_state": state["model"]["state"], "research_review": state["research_review"], "scope": "local cumulative status digest; no external message or scientific publication"}
    atomic(root / "digests" / (weekly["week"] + ".json"), weekly)


def launch_state(label, arguments):
    """Classify the registration using its live command and explicit absence."""
    target = f"gui/{os.getuid()}/{label}"
    try:
        result = subprocess.run(["launchctl", "print", target], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if result.returncode != 0:
        missing = re.search(r'Could not find service "?' + re.escape(label) + r'(?:"|\s|$)',
                            result.stderr + result.stdout, re.IGNORECASE)
        return "absent" if missing else "unknown"
    match = re.search(r"(?m)^\s*arguments = \{\s*\n(.*?)^\s*\}", result.stdout, re.DOTALL)
    if match is None:
        return "unknown"
    actual = [argument.strip() for argument in match[1].splitlines()]
    return "owned" if actual == arguments else "foreign"


def schedule_path(label):
    return Path.home() / "Library/LaunchAgents" / (label + ".plist")


def load_schedule(path, label, arguments):
    if path.is_symlink():
        raise ValueError("schedule plist cannot be a symlink")
    if not path.exists():
        return None
    saved = plistlib.loads(path.read_bytes())
    if not isinstance(saved, dict) or saved.get("Label") != label or saved.get("ProgramArguments") != arguments:
        raise ValueError("schedule belongs to another runtime")
    return saved


@contextmanager
def lifecycle_lock():
    lock = schedule_path(LABEL).with_suffix(".lock")
    with runner.exclusive(lock) as fd:
        if fd is None:
            raise ValueError("another schedule transition is active")
        yield


def predecessor_paused(old):
    with closing(sqlite3.connect((old / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        paused = db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
    if paused == ("1",):
        return True
    if paused == ("0",):
        return False
    return None


def schedule_arguments(root, config=None):
    """Exact frozen launcher identity; old runtimes retain their legacy wrapper."""
    root = Path(root)
    cfg = read(root / "config.json") if config is None else config
    protocol = cfg.get("launch_protocol")
    if protocol is None:
        return [str(root / "control"), "scheduled-cycle"]
    if protocol != "python-entry-v1" or not Path(cfg["python"]).is_absolute():
        raise ValueError("unrecognised standing launch protocol")
    return [cfg["python"], "-B", str(root / "snapshot/control.py"), "--root", str(root), "scheduled-cycle"]


def schedule_definition(root, config=None):
    """Keep launchd's pre-exec paths outside Documents; research data stay put.

    The authorised Python process reads the protected snapshot and data itself.
    This does not grant permission or establish that macOS will allow execution.
    """
    root = Path(root)
    cfg = read(root / "config.json") if config is None else config
    args = schedule_arguments(root, cfg)
    direct = cfg.get("launch_protocol") == "python-entry-v1"
    folder = Path.home().resolve() / "Library/Logs/PDAC" / key_for(str(root))[:16] if direct else root / "logs"
    if direct and folder.resolve() != folder:
        raise ValueError("standing log location traverses a symlink")
    return {"Label": LABEL, "ProgramArguments": args,
            "WorkingDirectory": str(folder if direct else root),
            "StartInterval": INTERVAL, "RunAtLoad": False, "ProcessType": "Background",
            "Nice": 10, "EnvironmentVariables": THREADS,
            "StandardOutPath": str(folder / "schedule-latest.json"),
            "StandardErrorPath": str(folder / "schedule-errors.log")}


def bootstrap(path):
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(path)],
                   check=True, capture_output=True, timeout=15)


def activation_evidence(root, revision):
    """An inherited successful pilot cannot certify a changed installed revision."""
    with closing(discovery.connect(root)) as db:
        rows = db.execute("SELECT id,receipt FROM cycles WHERE finished IS NOT NULL ORDER BY id DESC").fetchall()
    for row in rows:
        receipt = json.loads(row["receipt"])
        worker = receipt.get("worker", {})
        searches = receipt.get("discovery", {}).get("searches", [])
        if (receipt.get("source_revision") == revision and worker.get("status") == "verified"
                and worker.get("post_health") is True
                and any(item.get("sha256") for item in searches)):
            return {"cycle_id": row["id"], "source_revision": revision,
                    "worker_key": worker["key"], "successful_public_searches": sum(bool(x.get("sha256")) for x in searches)}
    raise ValueError("current revision needs a real public search and verified qualification pilot")


def install(root):
    cfg = runner.verify_snapshot(root, require_execution=True)
    old = Path(cfg["predecessor"])
    old_args = [str(old / "control"), "dispatch"]
    args = schedule_arguments(root)
    with lifecycle_lock(), runner.exclusive(root / "cycle.lock") as cycle_fd:
        if cycle_fd is None:
            raise ValueError("wait for active successor cycle before cutover")
        with runner.exclusive(old / "dispatcher.lock") as old_fd:
            if old_fd is None:
                raise ValueError("wait for active predecessor worker before cutover")
            check_predecessor(root)
            state = status(root)
            if (state["mode"] != "real" or state["paused"] or not state["released"] or not state["pilot_verified"]
                    or not state["counts"]["metadata_qualifications_completed"] or not state["last_successful_discovery_uk"]):
                raise ValueError("verified real discovery and qualification pilot required")
            if (root / "review-preparation.json").exists():
                from . import review_upgrade
                pilot = review_upgrade.activation_evidence(root)
            else:
                pilot = activation_evidence(root, cfg["source_revision"])
            if not any(job["key"] == pilot["worker_key"] and job["state"] == "verified" for job in state["jobs"]):
                raise ValueError("current revision pilot no longer verified")
            if (predecessor_paused(old) is not True or launch_state(runner.LABEL, old_args) != "absent"
                    or schedule_path(runner.LABEL).exists() or schedule_path(runner.LABEL).is_symlink()):
                raise ValueError("predecessor consumer must be paused and verified unregistered before cutover")
            for job in state["jobs"]:
                if job["state"] == "verified" and not current_output(root, job["key"], job["output_hash"]):
                    raise ValueError("current pilot integrity")
            if not health.probe(root)["healthy"]:
                raise ValueError("host health gate")
            path = schedule_path(LABEL)
            plist = schedule_definition(root, cfg)
            Path(plist["StandardOutPath"]).parent.mkdir(parents=True, exist_ok=True)
            saved = load_schedule(path, LABEL, args)
            live = launch_state(LABEL, args)
            if live in ("unknown", "foreign") or (live == "owned" and saved is None):
                raise ValueError("successor registration ownership unverified")
            if saved is not None and saved != plist:
                raise ValueError("existing successor plist does not match this schedule")
            if saved is None:
                with path.open("xb") as out:
                    plistlib.dump(plist, out)
                    out.flush()
                    os.fsync(out.fileno())
            if live == "absent":
                # Leave the owned plist for an explicit retry if bootstrap fails.
                bootstrap(path)
            if (launch_state(LABEL, args) != "owned" or launch_state(runner.LABEL, old_args) != "absent"
                    or predecessor_paused(old) is not True):
                raise RuntimeError("exclusive successor registration not verified")
            atomic(root / "cutover.json", {"installed_revision": state["installed_revision"],
                                           "observed_uk": uk_time(time.time()), "old_registered": False,
                                           "new_registered": True, "label": LABEL, "interval_seconds": INTERVAL,
                                           "activation_basis": pilot,
                                           "current_revision_pilot": pilot if "kind" not in pilot else None})


def uninstall_owned(root):
    path = schedule_path(LABEL)
    args = schedule_arguments(root)
    saved = load_schedule(path, LABEL, args)
    live = launch_state(LABEL, args)
    if live in ("foreign", "unknown") or (live == "owned" and saved is None):
        raise ValueError("successor registration ownership unverified")
    runner.pause(root)
    if live == "owned":
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"],
                       capture_output=True, timeout=15)
        if launch_state(LABEL, args) != "absent":
            raise RuntimeError("unload not verified; plist retained")
    if saved is not None:
        path.unlink()


def uninstall(root):
    with lifecycle_lock():
        uninstall_owned(root)


def rollback(root):
    config = runner.verify_snapshot(root, require_execution=True)
    old = Path(config["predecessor"])
    old_args = [str(old / "control"), "dispatch"]
    new_args = schedule_arguments(root)
    old_plist = schedule_path(runner.LABEL)
    with lifecycle_lock():
        uninstall_owned(root)
        with runner.exclusive(root / "cycle.lock") as cycle_fd, runner.exclusive(root / "dispatcher.lock") as worker:
            if cycle_fd is None or worker is None:
                raise ValueError("wait for active successor work before rollback")
            with runner.exclusive(old / "dispatcher.lock") as old_fd:
                if old_fd is None:
                    raise ValueError("wait for active predecessor worker before rollback")
                check_predecessor(root)
                saved = load_schedule(old_plist, runner.LABEL, old_args)
                live = launch_state(runner.LABEL, old_args)
                if live in ("unknown", "foreign") or (live == "owned" and saved is None):
                    raise ValueError("predecessor registration ownership unverified")
                subprocess.run([str(old / "control"), "resume"], check=True, capture_output=True, timeout=15)
                if live == "absent":
                    if saved is None:
                        subprocess.run([str(old / "control"), "install-launchd"], check=True,
                                       capture_output=True, timeout=30)
                    else:
                        bootstrap(old_plist)
                if (launch_state(LABEL, new_args) != "absent" or launch_state(runner.LABEL, old_args) != "owned"
                        or predecessor_paused(old) is not False):
                    raise RuntimeError("exclusive predecessor rollback not verified")
                atomic(root / "rollback.json", {"observed_uk": uk_time(time.time()), "new_registered": False,
                                                "old_registered": True, "old_root": str(old)})
    return {"status": "rolled_back", "predecessor_retained": True}


def command(root, args):
    config = runner.verify_snapshot(root, require_execution=True)
    name = args.command
    if name not in runner.restart_safety.PASSIVE_COMMANDS:
        hold = runner.restart_safety.config_hold(config)
        if hold:
            return hold
    if name == "status": return status(root)
    if name == "review-status": return review.status(root)
    if name == "review-commission": return review.commission(root, args.authorization)
    if name == "review-commission-recovery": return review.commission(root, args.authorization, recovery=True)
    if name == "review-activate": return review.activate(root, args.authorization)
    if name == "review-hold": return review.hold(root, args.reason)
    if name == "review-upgrade-release":
        from .review_upgrade import release_upgrade
        return release_upgrade(root, args.authorization)
    if name == "review-import":
        with runner.exclusive(root / "cycle.lock") as lock:
            if lock is None: return {"status": "busy"}
            return review.import_review(root, args.packet_id, review.read_response(args.response))
    if name in ("dispatch", "scheduled-cycle", "discover"):
        natural = name == "scheduled-cycle" and os.environ.get("XPC_SERVICE_NAME") == LABEL and os.getppid() == 1
        return cycle(root, trigger="launchd" if natural else "manual", force_discovery=name == "discover")
    if name == "commission":
        from .commissioning import commission
        return commission(root, read(args.disposition))
    if name == "commission-stop":
        from .commissioning import stop
        return stop(root)
    if name == "submit":
        return admission.admit_assignment(root, read(args.assignment))
    if name in ("pause", "stop"):
        runner.pause(root); return {"status": "pause_requested"}
    if name == "resume":
        runner.resume(root, args.release_pause); return {"status": "resumed", "model_lane": "remains_paused"}
    if name == "install-launchd":
        install(root); return {"status": "registered", "label": LABEL}
    if name == "uninstall":
        uninstall(root); return {"status": "unregistered_runtime_retained"}
    if name == "rollback": return rollback(root)
    if name == "model-status":
        report = review.model_status(root) if review.policy(root) is not None else model_guard.refresh(root)
        report["checked_at"] = time.time()
        atomic(root / "model-status.json", report); return report
    raise ValueError("unregistered successor command")
