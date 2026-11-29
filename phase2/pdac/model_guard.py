"""Read subscription status and exercise proposal controls with synthetic fixtures."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import selectors
import shutil
import sqlite3
import subprocess
import tempfile
import time

from .common import key_for

MODEL = "gpt-6.2-sol"
EFFORT = "medium"
TIER = "standard"
WEEK_MINUTES = 7 * 24 * 60
DAY_SECONDS = 24 * 60 * 60
MAX_TURN_SECONDS = 300
MAX_OBSERVATION_AGE = 60
RESERVE_PERCENT = 25
MAX_RPC_BYTES = 1024 * 1024
MAX_READ_SECONDS = 13
PRODUCTION_STATE = "paused_unprotected_subscription_reserve"
FIXTURE_BUCKET = "codex"
METHODS = frozenset({
    "missingness", "batch_effect", "external_validation", "endpoint_sensitivity",
})
OPTIONS = frozenset({
    "report_descriptive_only", "audit_public_metadata", "request_human_methods_review",
})
WORKSTREAMS = frozenset({"PCR-001", "PCR-002", "PCR-003", "PCR-004", "PCR-005"})
RPC_METHODS = frozenset({"initialize", "account/read", "model/list", "account/rateLimits/read"})


def _weekly_remaining(payload, bucket_id, observed, now, *, telemetry_only=False):
    """Return a percentage and reset only for a fresh, identifiable weekly bucket."""
    if type(observed) not in (int, float) or not 0 <= now - observed <= MAX_OBSERVATION_AGE:
        return None, "weekly_observation_stale"
    buckets = payload.get("rateLimitsByLimitId") if isinstance(payload, dict) else None
    if not isinstance(buckets, dict) or not isinstance(buckets.get(bucket_id), dict):
        return None, "weekly_bucket_unverified"
    bucket = buckets[bucket_id]
    if bucket.get("limitId") != bucket_id:
        return None, "weekly_bucket_unverified"
    if not telemetry_only and (bucket.get("rateLimitReachedType") is not None
                               or bucket.get("spendControlReached", False) is not False):
        return None, "limit_or_spend_control"
    windows = []
    for name in ("primary", "secondary"):
        window = bucket.get(name)
        if window is None:
            continue
        if not isinstance(window, dict) or type(window.get("windowDurationMins")) is not int:
            return None, "weekly_bucket_unverified"
        if window["windowDurationMins"] == WEEK_MINUTES:
            windows.append(window)
    if len(windows) != 1:
        return None, "weekly_bucket_unverified"
    used = windows[0].get("usedPercent")
    reset = windows[0].get("resetsAt")
    if type(used) is not int or not 0 <= used <= 100:
        return None, "weekly_bucket_unverified"
    if type(reset) is not int or not now < reset <= observed + WEEK_MINUTES * 60:
        return None, "weekly_bucket_unverified"
    return {"remaining_percent": 100 - used, "resets_at": reset}, None


def _catalog_support(result):
    models = result.get("data", [])
    if not isinstance(models, list):
        return {"model_visible": None, "medium_advertised": None, "standard_advertised": None}
    matches = [model for model in models if isinstance(model, dict) and model.get("id") == MODEL and model.get("model") == MODEL]
    if len(matches) != 1:
        return {"model_visible": False if not matches and result.get("nextCursor") is None else None,
                "medium_advertised": None, "standard_advertised": None}
    model = matches[0]
    efforts = model.get("supportedReasoningEfforts")
    tiers = model.get("serviceTiers")
    # A null default can mean a provider default. Only report explicit evidence.
    advertised = None
    if isinstance(tiers, list):
        advertised = any(isinstance(tier, dict) and tier.get("id") in {"standard", "default"} for tier in tiers)
    if model.get("defaultServiceTier") in ("standard", "default"):
        advertised = True
    return {
        "model_visible": model.get("hidden") is False,
        "medium_advertised": (any(isinstance(effort, dict) and effort.get("reasoningEffort") == EFFORT
                                  for effort in efforts) if isinstance(efforts, list) else None),
        "standard_advertised": advertised,
    }


class _StatusProtocol:
    """One stdio session restricted to read-only account and catalog methods."""

    def __init__(self, process, deadline):
        self.process = process
        self.deadline = deadline
        self.buffer = bytearray()
        self.total_read = 0
        self.sequence = 0

    def send(self, message):
        self.process.stdin.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, method, params=None):
        if method not in RPC_METHODS:
            raise ValueError("unsupported_status_method")
        self.sequence += 1
        message = {"id": self.sequence, "method": method}
        if params is not None:
            message["params"] = params
        self.send(message)
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while time.monotonic() < self.deadline:
                newline = self.buffer.find(b"\n")
                if newline >= 0:
                    raw = bytes(self.buffer[:newline])
                    del self.buffer[:newline + 1]
                    response = json.loads(raw)
                    if not isinstance(response, dict):
                        raise ValueError("invalid_status_response")
                    if response.get("id") == self.sequence and "method" not in response:
                        result = response.get("result")
                        if not isinstance(result, dict) or "error" in response:
                            raise ValueError("status_request_failed")
                        return result
                    continue
                if not selector.select(max(0, self.deadline - time.monotonic())):
                    break
                chunk = os.read(self.process.stdout.fileno(), 8192)
                self.total_read += len(chunk)
                if not chunk or self.total_read > MAX_RPC_BYTES:
                    raise ValueError("status_stream_unavailable")
                self.buffer.extend(chunk)
        raise TimeoutError("status_deadline_exceeded")


def refresh(root):
    """Observe status without sending a model turn or persisting account data.

    The caller owns status publication under its runtime root. Every return
    keeps the production model lane paused, even when quota can be observed.
    """
    del root
    status = {
        "state": PRODUCTION_STATE, "model": MODEL, "effort": EFFORT, "tier": TIER,
        "model_calls": 0, "subscription_observed": None, "model_visible": None,
        "medium_advertised": None, "standard_advertised": None,
        "weekly_windows": [], "weekly_model_bucket_verified": False,
    }
    executable = shutil.which("codex") or Path.home() / ".local/bin/codex"
    if not Path(executable).is_file():
        return {**status, "telemetry": "client_unavailable"}
    deadline = time.monotonic() + MAX_READ_SECONDS
    status["telemetry"] = "initialization_unavailable"
    # Inherit only what this local client needs for its existing managed login.
    env = {name: os.environ[name] for name in
           ("HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG") if name in os.environ}
    try:
        temporary = tempfile.TemporaryDirectory(prefix="pdac-codex-read-")
    except OSError:
        return {**status, "telemetry": "temporary_state_unavailable"}
    with temporary as cwd:
        try:
            process = subprocess.Popen(
                [executable, "app-server", "--stdio",
                 "-c", 'forced_login_method="chatgpt"', "-c", 'model_provider="openai"',
                 "-c", f"sqlite_home={json.dumps(cwd)}", "-c", f"log_dir={json.dumps(cwd)}",
                 "-c", "analytics.enabled=false", "-c", 'otel.exporter="none"',
                 "-c", 'otel.trace_exporter="none"', "-c", 'otel.metrics_exporter="none"'],
                cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return {**status, "telemetry": "client_unavailable"}
        try:
            rpc = _StatusProtocol(process, deadline)
            rpc.request("initialize", {"clientInfo": {"name": "pdac_subscription_status", "version": "1.0"}})
            rpc.send({"method": "initialized"})
            status["telemetry"] = "account_status_unavailable"
            account = rpc.request("account/read", {"refreshToken": False}).get("account")
            status["subscription_observed"] = isinstance(account, dict) and account.get("type") == "chatgpt"
            if not status["subscription_observed"]:
                return {**status, "telemetry": "subscription_unverified"}
            try:
                status.update(_catalog_support(rpc.request("model/list", {"includeHidden": False, "limit": 100})))
            except (OSError, ValueError):
                pass
            status["telemetry"] = "quota_unavailable"
            payload = rpc.request("account/rateLimits/read")
            observed = time.time()
            buckets = payload.get("rateLimitsByLimitId")
            if isinstance(buckets, dict):
                # Report numerics only. Bucket names and authorization metadata
                # are unnecessary here, and the model-to-bucket map is unknown.
                for bucket_id in buckets:
                    weekly, _ = _weekly_remaining(payload, bucket_id, observed, observed, telemetry_only=True)
                    if weekly is not None:
                        status["weekly_windows"].append(weekly)
            elif isinstance(payload.get("rateLimits"), dict):
                legacy = payload["rateLimits"]
                bucket_id = legacy.get("limitId")
                if type(bucket_id) is str:
                    weekly, _ = _weekly_remaining({"rateLimitsByLimitId": {bucket_id: legacy}},
                                                  bucket_id, observed, observed, telemetry_only=True)
                    if weekly is not None:
                        status["weekly_windows"].append(weekly)
            status["weekly_windows"].sort(key=lambda item: (item["resets_at"], item["remaining_percent"]))
            return {**status, "telemetry": "weekly_observed" if status["weekly_windows"] else "weekly_unverified",
                    "observed_at": int(observed)}
        except (TimeoutError, OSError, ValueError, RecursionError):
            return status
        finally:
            process.kill()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
            process.stdin.close()
            process.stdout.close()


@dataclass(frozen=True)
class FixtureQuestion:
    """Approved public methods vocabulary only. No prompt or identifiers from users."""

    workstream: str
    method: str

    def __post_init__(self):
        if self.workstream not in WORKSTREAMS or self.method not in METHODS:
            raise ValueError("unsupported_public_methods_metadata")

    def input(self):
        return {"workstream": self.workstream, "method": self.method}


@dataclass(frozen=True)
class FixtureEvidence:
    quota: dict
    observed: float
    subscription: bool = True
    model: str = MODEL
    effort: str = EFFORT
    tier: str = TIER
    tools_available: tuple = ()


@dataclass(frozen=True)
class FixtureTransport:
    """Declarative fake. No callable or production transport injection point."""

    response: bytes
    delay: float = 0
    fail: bool = False

    def propose(self, request, timeout):
        if request["tools"] or request["network"] or request["files"] or request["connectors"]:
            raise ValueError("fixture_not_isolated")
        if self.delay >= timeout:
            time.sleep(timeout)
            raise TimeoutError
        time.sleep(self.delay)
        if self.fail:
            raise RuntimeError("fixture_transport_failure")
        return self.response


def _connect(root):
    if not (root / "model-fixture-only").is_file():
        raise ValueError("fixture_runtime_required")
    db = sqlite3.connect(root / "model-fixture.sqlite3", isolation_level=None, timeout=1)
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS attempts (
          id INTEGER PRIMARY KEY, question TEXT NOT NULL UNIQUE, started REAL NOT NULL,
          deadline REAL NOT NULL, outcome TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS lane (
          id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL,
          generation INTEGER NOT NULL);
        INSERT OR IGNORE INTO lane VALUES (1, 1, 0);
    """)
    return db


def set_fixture_pause(root, paused):
    if type(paused) is not bool:
        raise ValueError("invalid_fixture_pause")
    db = _connect(root)
    try:
        return db.execute(
            "UPDATE lane SET paused=?, generation=generation+1 WHERE id=1 RETURNING generation",
            (paused,),
        ).fetchone()[0]
    finally:
        db.close()


def _reserve(db, question, evidence, generation, timeout):
    db.execute("BEGIN IMMEDIATE")
    with db:
        now = time.time()
        if db.execute("SELECT paused,generation FROM lane WHERE id=1").fetchone() != (0, generation):
            return None, "fixture_paused_or_superseded"
        if (evidence.subscription is not True
                or (evidence.model, evidence.effort, evidence.tier, evidence.tools_available)
                != (MODEL, EFFORT, TIER, ())):
            return None, "fixture_execution_unverified"
        weekly, reason = _weekly_remaining(evidence.quota, FIXTURE_BUCKET, evidence.observed, now)
        if weekly is None:
            return None, reason
        if weekly["remaining_percent"] <= RESERVE_PERCENT:
            return None, "weekly_below_conservative_reserve"
        if db.execute("SELECT 1 FROM attempts WHERE question=?", (question,)).fetchone():
            return None, "duplicate_methods_question"
        if db.execute("SELECT 1 FROM attempts WHERE outcome='reserved' AND deadline>?", (now,)).fetchone():
            return None, "fixture_attempt_in_progress"
        daily, weekly = db.execute(
            """SELECT COALESCE(SUM(started>?),0), COUNT(*) FROM attempts WHERE started>?""",
            (now - DAY_SECONDS, now - 7 * DAY_SECONDS),
        ).fetchone()
        if daily >= 1 or weekly >= 3:
            return None, "fixture_attempt_budget_exhausted"
        return db.execute(
            "INSERT INTO attempts(question,started,deadline,outcome) VALUES(?,?,?,'reserved')",
            (question, now, now + timeout),
        ).lastrowid, None


def _parse_proposal(raw):
    if type(raw) is not bytes or len(raw) > 1024:
        raise ValueError("invalid_proposal")
    def distinct_pairs(pairs):
        parsed = dict(pairs)
        if len(pairs) != len(parsed):
            raise ValueError("invalid_proposal")
        return parsed
    parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=distinct_pairs)
    if not isinstance(parsed, dict) or set(parsed) != {"next_step", "evidence"}:
        raise ValueError("invalid_proposal")
    if parsed["evidence"] != "proposal_only" or type(parsed["next_step"]) is not str or parsed["next_step"] not in OPTIONS:
        raise ValueError("invalid_proposal")
    return parsed


def exercise_fixture(root, question, evidence, generation, transport, *, timeout=MAX_TURN_SECONDS):
    """Spend exactly one synthetic reservation when admitted, including on failure."""
    if (type(question) is not FixtureQuestion or type(evidence) is not FixtureEvidence
            or type(transport) is not FixtureTransport or type(generation) is not int):
        raise ValueError("explicit_fixture_required")
    if type(timeout) not in (int, float) or not 0 < timeout <= MAX_TURN_SECONDS:
        raise ValueError("invalid_fixture_timeout")
    end = time.monotonic() + timeout
    db = _connect(root)
    try:
        attempt, reason = _reserve(db, key_for(question.input()), evidence, generation, timeout)
        if attempt is None:
            return {"state": reason, "fixture_attempts": 0, "model_calls": 0}
        request = {"model": MODEL, "effort": EFFORT, "tier": TIER, "tools": [],
                   "network": False, "files": False, "connectors": False,
                   "input": question.input(),
                   "output_schema": {
                       "type": "object",
                       "properties": {
                           "next_step": {"type": "string", "enum": sorted(OPTIONS)},
                           "evidence": {"type": "string", "enum": ["proposal_only"]},
                       },
                       "required": ["next_step", "evidence"],
                       "additionalProperties": False,
                   }}
        proposal = None
        try:
            if db.execute("SELECT paused,generation FROM lane WHERE id=1").fetchone() != (0, generation):
                outcome = "fixture_paused_or_superseded"
            elif time.monotonic() >= end:
                outcome = "fixture_timeout"
            else:
                proposal = _parse_proposal(transport.propose(request, max(0, end - time.monotonic())))
                outcome = "fixture_proposal_ready" if time.monotonic() < end else "fixture_timeout"
        except TimeoutError:
            outcome = "fixture_timeout"
        except (UnicodeError, ValueError, RecursionError):
            outcome = "fixture_invalid_proposal"
        except RuntimeError:
            outcome = "fixture_transport_failure"
        db.execute("BEGIN IMMEDIATE")
        try:
            if db.execute("SELECT paused,generation FROM lane WHERE id=1").fetchone() != (0, generation):
                outcome = "fixture_paused_or_superseded"
            db.execute("UPDATE attempts SET outcome=? WHERE id=?", (outcome, attempt))
            db.commit()
        except BaseException:
            db.rollback()
            raise
        result = {"state": outcome, "fixture_attempts": 1, "model_calls": 0}
        if outcome == "fixture_proposal_ready":
            result["proposal"] = proposal
        return result
    finally:
        db.close()
