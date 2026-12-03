"""Evidence-driven research planning. Model prose never changes scientific authority.

Production turns require a separately commissioned, frozen subscription-only
transport. Review authority never changes scientific eligibility or methods.
"""
from contextlib import closing, ExitStack
from hashlib import sha256
import base64
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time

from . import admission, discovery, ledger, review_packet, review_transport, runner
from .common import atomic, canonical, digest, key_for, read
from .qualification import unique_object, invalid_number

STREAMS = tuple(f"PCR-{n:03}" for n in range(1, 6))
DISPOSITIONS = ("hold", "continue_metadata", "reserved_decision", "complete_existing_scope")
CATEGORIES = ("new_method", "new_test", "held_out_access", "numerical_analysis", "controlled_access", "contact", "spend", "publication")
POLICY = {
    "schema_version": 2, "policy_version": "review-v2", "minimum_interval_seconds": 86400,
    "weekly_interval_seconds": 604800, "new_metadata_threshold": 10,
    "maximum_attempts_per_day": 1, "maximum_attempts_per_week": 3,
    "commissioning_allowance_version": 1, "maximum_recovery_reservations": 3,
    "routine_budget_excludes_commissioning": True,
    "maximum_turn_seconds": 300, "maximum_packet_age_seconds": 86400,
    "maximum_response_bytes": 24000, "production_reasoning": "commissioned_subscription_only",
    "subscription_reserve": None, "allow_credit_use": False,
    "model": "gpt-5.6-luna", "reasoning_effort": "medium", "service_tier": "standard",
    "wire_service_tier": "default",
    "scope": "metadata-informed research planning; no scientific gate is opened by a review",
}


def policy(root):
    path = root / "snapshot/review-policy.json"
    if not path.exists():
        return None  # Old frozen installations keep their existing behavior.
    config = read(root / "config.json")
    if digest(path) != config["snapshot_sha256"].get("review-policy.json") or read(path) != POLICY:
        raise ValueError("review policy is not the reviewed pinned version")
    return POLICY


def connect(root):
    db = discovery.connect(root)
    db.executescript("""
      CREATE TABLE IF NOT EXISTS research_reviews (
        id TEXT PRIMARY KEY, packet TEXT NOT NULL, created REAL NOT NULL,
        status TEXT NOT NULL, reason TEXT, response TEXT, origin TEXT,
        guard TEXT NOT NULL, job_key TEXT, receipt TEXT, bound_at REAL);
      CREATE TABLE IF NOT EXISTS research_review_bindings (
        review_id TEXT NOT NULL, observed REAL NOT NULL, guard TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS research_review_attempts (
        id INTEGER PRIMARY KEY, review_id TEXT UNIQUE NOT NULL,
        started REAL NOT NULL, deadline REAL NOT NULL, outcome TEXT NOT NULL,
        kind TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS research_review_control (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), state TEXT NOT NULL,
        config_sha256 TEXT NOT NULL, authorization TEXT NOT NULL,
        pilot_id TEXT, reason TEXT, updated REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS research_review_control_history (
        id INTEGER PRIMARY KEY, observed REAL NOT NULL, receipt TEXT NOT NULL);
    """)
    columns = {r["name"] for r in db.execute("PRAGMA table_info(research_reviews)")}
    if "bound_at" not in columns:
        with db: db.execute("ALTER TABLE research_reviews ADD COLUMN bound_at REAL")
    columns = {r["name"] for r in db.execute("PRAGMA table_info(research_review_attempts)")}
    for name, kind in (("dispatch_started", "REAL"), ("completed", "REAL"), ("transport_receipt", "TEXT"),
                       ("failure_diagnostic", "TEXT"), ("purpose", "TEXT"), ("authorization_id", "TEXT")):
        if name not in columns:
            with db: db.execute(f"ALTER TABLE research_review_attempts ADD COLUMN {name} {kind}")
    return db


def guard(root):
    """A pause/resume transition invalidates a pending actionable interpretation."""
    from .commissioning import blocked_reason
    with closing(sqlite3.connect((root / "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        settings = dict(db.execute("SELECT key,value FROM settings"))
    return {"paused": settings.get("paused") != "0", "released": settings.get("released") == "1",
            "pause_generation": settings.get("review_pause_generation", "0"),
            "hold": blocked_reason(root), "config_sha256": digest(root / "config.json")}


def attempt_counts(root):
    """Read durable reservations and dispatch boundaries, including failed turns."""
    zero = {"reservations": 0, "dispatch_attempts": 0, "completed": 0, "accepted": 0}
    path = Path(root) / "programme.sqlite3"
    if not path.exists(): return zero
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='research_review_attempts'").fetchone():
            return zero
        columns = {r[1] for r in db.execute("PRAGMA table_info(research_review_attempts)")}
        zero["reservations"] = db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='production'").fetchone()[0]
        zero["accepted"] = db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='production' AND outcome='accepted'").fetchone()[0]
        if "dispatch_started" in columns:
            zero["dispatch_attempts"], zero["completed"] = db.execute(
                "SELECT count(dispatch_started),count(completed) FROM research_review_attempts WHERE kind='production'").fetchone()
    return zero


def _commissioned_ids(db):
    """Classify inherited pilots without changing their historical attempt rows."""
    result = set()
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='research_review_control_history'").fetchone():
        return result
    for row in db.execute("SELECT receipt FROM research_review_control_history"):
        try:
            receipt = json.loads(row[0])
            identifier = receipt.get("pilot_id")
            if type(identifier) is str and re.fullmatch(r"[a-f0-9]{64}", identifier):
                result.add(identifier)
        except (ValueError, TypeError, AttributeError):
            pass  # Unverifiable history never earns a routine-budget exemption.
    return result


def _purpose(row, commissioned):
    purpose = row.get("purpose")
    if purpose in {"initial_commissioning", "commissioning_recovery", "routine"}:
        return purpose
    if purpose is not None: return "routine"
    return "initial_commissioning" if row["review_id"] in commissioned else "routine"


def purpose_counts(root):
    """All production attempts remain visible, separately from routine cadence."""
    result = {name: {"reservations": 0, "dispatch_attempts": 0, "completed": 0, "accepted": 0}
              for name in ("initial_commissioning", "commissioning_recovery", "routine")}
    path = Path(root).resolve() / "programme.sqlite3"
    if not path.is_file(): return result
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='research_review_attempts'").fetchone(): return result
        commissioned = _commissioned_ids(db)
        for row in db.execute("SELECT * FROM research_review_attempts WHERE kind='production'"):
            item = dict(row)
            counts = result[_purpose(item, commissioned)]
            counts["reservations"] += 1
            counts["dispatch_attempts"] += item.get("dispatch_started") is not None
            counts["completed"] += item.get("completed") is not None
            counts["accepted"] += item["outcome"] == "accepted"
    return result


def _routine_budget(db, now):
    commissioned = _commissioned_ids(db)
    attempts = [dict(row) for row in db.execute("SELECT * FROM research_review_attempts WHERE kind='production'")]
    routine = [row for row in attempts if _purpose(row, commissioned) == "routine"]
    return (sum(row["started"] > now - 86400 for row in routine),
            sum(row["started"] > now - 604800 for row in routine))


def _recovery_binding(root, authorization, db, *, starting=False):
    """A verified successor can consume one slot of a fixed inherited allowance."""
    from hashlib import sha256
    from . import review_upgrade
    authority = review_upgrade.recovery_authority(root)
    config = read(root / "config.json")
    if (authority.get("new_config_sha256") != digest(root / "config.json")
            or authority.get("new_source_revision") != config["source_revision"]
            or authority.get("maximum_recovery_dispatches") != POLICY["maximum_recovery_reservations"]
            or authority.get("authorization_sha256") != sha256(authorization.encode()).hexdigest()
            or type(authority.get("authorization_id")) is not str
            or not re.fullmatch(r"[a-f0-9]{64}", authority["authorization_id"])):
        raise ValueError("commissioning recovery authority does not bind this runtime")
    control = db.execute("SELECT * FROM research_review_control WHERE singleton=1").fetchone()
    if starting and (control is None or control["state"] != "held"
                     or control["config_sha256"] == authority["new_config_sha256"]):
        raise ValueError("recovery requires the unchanged inherited commissioning hold")
    used = db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='production' AND purpose='commissioning_recovery' AND authorization_id=?",
                      (authority["authorization_id"],)).fetchone()[0]
    inherited = {row[0] for row in db.execute("SELECT DISTINCT authorization_id FROM research_review_attempts WHERE kind='production' AND purpose='commissioning_recovery'")}
    if inherited - {authority["authorization_id"]}:
        raise ValueError("commissioning recovery authorization changed")
    if used >= POLICY["maximum_recovery_reservations"]:
        raise ValueError("commissioning recovery allowance exhausted")
    for row in db.execute("SELECT r.packet FROM research_review_attempts a JOIN research_reviews r ON r.id=a.review_id WHERE a.kind='production'"):
        if json.loads(row[0])["content"].get("runtime_revision") == config["source_revision"]:
            raise ValueError("commissioning recovery already consumed for this frozen revision")
    return authority


def _write_private_artifact(root, identifier, filename, payload):
    """Exclusive local evidence; a failed or partial write is never overwritten."""
    if (type(identifier) is not str or not re.fullmatch(r"[a-f0-9]{64}", identifier)
            or filename not in {"transport-private.json", "response-private.json"}):
        raise ValueError("invalid private review artifact identity")
    raw = canonical(payload) + b"\n"
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(root, directory_flags)
        stack.callback(os.close, directory)
        for component in ("reviews", identifier):
            directory = os.open(component, directory_flags, dir_fd=directory)
            stack.callback(os.close, directory)
        fd = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(directory)
    return sha256(raw).hexdigest()


def _retain_private_response(root, identifier, raw):
    """Retain returned bytes before validation without trusting their contents."""
    try:
        if type(raw) is not bytes:
            return {"private_response_retained": False}
        prefix = raw[:review_transport.MAX_OUTPUT_BYTES]
        private = {"schema_version": 1, "encoding": "base64",
                   "response_base64": base64.b64encode(prefix).decode("ascii"),
                   "response_sha256": sha256(raw).hexdigest(), "response_bytes": len(raw),
                   "retained_bytes": len(prefix), "truncated": len(prefix) != len(raw)}
        checksum = _write_private_artifact(root, identifier, "response-private.json", private)
        return {"private_response_retained": True, "private_response_sha256": checksum,
                "private_response_truncated": private["truncated"]}
    except Exception:
        # Auxiliary evidence cannot replace the original acceptance or rejection.
        return {"private_response_retained": False}


def _retain_private_failure(root, identifier, error):
    """Best-effort private event identity; only retention metadata escapes."""
    try:
        private = review_transport.private_event_diagnostic(error)
        if private is None: return {}
        if (type(private) is not dict or set(private) != {"schema_version", "event_method", "method_sha256", "truncated"}
                or type(private["schema_version"]) is not int or private["schema_version"] != 1
                or type(private["event_method"]) is not str or len(private["event_method"]) > 256
                or type(private["method_sha256"]) is not str or not re.fullmatch(r"[a-f0-9]{64}", private["method_sha256"])
                or type(private["truncated"]) is not bool
                or type(identifier) is not str or not re.fullmatch(r"[a-f0-9]{64}", identifier)):
            return {"private_diagnostic_retained": False}
        checksum = _write_private_artifact(root, identifier, "transport-private.json", private)
        return {"private_diagnostic_retained": True, "private_diagnostic_sha256": checksum}
    except Exception:
        # Diagnostics are subordinate to the already persisted rejection/hold.
        return {"private_diagnostic_retained": False}


def activation_status(root):
    """Local control state is separate from scientific commissioning authority."""
    root = Path(root).resolve()
    default = {"state": "awaiting_commissioning", "pilot_id": None}
    path = root / "programme.sqlite3"
    if not path.exists(): return default
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='research_review_control'").fetchone(): return default
        row = db.execute("SELECT * FROM research_review_control WHERE singleton=1").fetchone()
        if row is None: return default
        result = dict(row)
        if result["config_sha256"] != digest(root / "config.json"):
            return {**result, "state": "held", "reason": "review_configuration_changed"}
        if result["state"] in {"pilot_passed", "active"}:
            pilot = db.execute("SELECT r.status,r.response,r.origin,a.outcome,a.dispatch_started,a.completed,a.transport_receipt FROM research_reviews r JOIN research_review_attempts a ON a.review_id=r.id WHERE r.id=? AND a.kind='production'", (result["pilot_id"],)).fetchone()
            if (pilot is None or pilot["origin"] != "production_model" or pilot["outcome"] != "accepted"
                    or pilot["dispatch_started"] is None or pilot["completed"] is None or pilot["response"] is None
                    or pilot["status"] not in {"accepted_metadata_plan", "reviewed_no_action", "applying", "applied", "superseded"}):
                return {**result, "state": "held", "reason": "pilot_receipt_invalid"}
            try:
                _, packet = _row(db, result["pilot_id"])
                validate_response(pilot["response"].encode(), packet)
                transport = json.loads(pilot["transport_receipt"])
                start, finish = transport["dispatch"], transport["completion"]
                for key, expected in (("model", POLICY["model"]), ("effort", POLICY["reasoning_effort"]),
                                      ("tier", POLICY["service_tier"]), ("wire_tier", POLICY["wire_service_tier"])):
                    if start[key] != expected or finish[key] != expected: raise ValueError("pilot transport configuration mismatch")
                if (type(start["thread_id"]) is not str or not start["thread_id"]
                        or start["thread_id"] != finish["thread_id"]
                        or type(start["turn_request_id"]) is not int
                        or type(finish["turn_request_id"]) is not int
                        or start["turn_request_id"] != finish["turn_request_id"]
                        or type(finish["turn_id"]) is not str or not finish["turn_id"]
                        or type(start.get("account_fingerprint")) is not str
                        or not re.fullmatch(r"[a-f0-9]{64}", start["account_fingerprint"])
                        or start["account_fingerprint"] != finish.get("account_fingerprint")
                        or finish["status"] != "completed"
                        or pilot["completed"] < pilot["dispatch_started"]):
                    raise ValueError("pilot transport identity mismatch")
            except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
                return {**result, "state": "held", "reason": "pilot_receipt_invalid"}
        return result


def _control(root, db, state, authorization, *, pilot_id=None, reason=None, expected_state=None, expected_control=None):
    receipt = {"state": state, "config_sha256": digest(root / "config.json"),
               "authorization": authorization, "pilot_id": pilot_id, "reason": reason, "updated": time.time()}
    with db:
        db.execute("BEGIN IMMEDIATE")
        if expected_state is not None:
            current = db.execute("SELECT state FROM research_review_control WHERE singleton=1").fetchone()
            actual = current["state"] if current else "awaiting_commissioning"
            if actual != expected_state:
                raise ValueError("review control changed concurrently")
        if expected_control is not None:
            actual = db.execute("SELECT * FROM research_review_control WHERE singleton=1").fetchone()
            if actual is None or dict(actual) != expected_control:
                raise ValueError("review control changed concurrently")
        db.execute("INSERT INTO research_review_control VALUES(1,?,?,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET state=excluded.state,config_sha256=excluded.config_sha256,authorization=excluded.authorization,pilot_id=excluded.pilot_id,reason=excluded.reason,updated=excluded.updated",
                   tuple(receipt[k] for k in ("state", "config_sha256", "authorization", "pilot_id", "reason", "updated")))
        db.execute("INSERT INTO research_review_control_history(observed,receipt) VALUES(?,?)", (receipt["updated"], canonical(receipt).decode()))
    return receipt


def hold(root, reason):
    """Review incidents remain held across ordinary worker pause/resume."""
    root = Path(root).resolve()
    previous = activation_status(root)
    with closing(connect(root)) as db:
        return _control(root, db, "held", previous.get("authorization", "incident"),
                        pilot_id=previous.get("pilot_id"), reason=reason)


def _authorization(value):
    if type(value) is not str or not 10 <= len(value.strip()) <= 2000:
        raise ValueError("explicit bounded review authorization required")


def commission(root, authorization, *, recovery=False):
    """One pilot per frozen revision; recovery needs inherited explicit authority."""
    from . import health
    root = Path(root).resolve()
    _authorization(authorization)
    if policy(root) is None or read(root / "config.json")["mode"] != "real":
        raise ValueError("real installed review runtime required")
    runner.verify_snapshot(root, require_execution=True)
    with runner.exclusive(root / "cycle.lock") as lock:
        if lock is None: return {"status": "busy"}
        current = guard(root)
        if current["paused"] or current["hold"] or not current["released"]:
            return {"status": "paused"}
        control = activation_status(root)
        if recovery:
            if control["state"] != "held": raise ValueError("only a failed commissioning hold can recover")
            with closing(connect(root)) as db:
                _recovery_binding(root, authorization, db, starting=True)
                inherited_control = dict(db.execute("SELECT * FROM research_review_control WHERE singleton=1").fetchone())
            expected_state = "held"
        else:
            if control["state"] != "awaiting_commissioning" or attempt_counts(root)["reservations"]:
                return {"status": "pilot_already_consumed"}
            expected_state = "awaiting_commissioning"
            inherited_control = None
        gate = review_transport.production_admission(root)
        if gate["status"] != "ready": return {"status": "blocked_capabilities", "capability_gate": gate}
        if not health.probe(root)["healthy"]: return {"status": "operationally_deferred"}
        with closing(ledger.connect(root)) as jobs:
            if jobs.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0] >= 2:
                return {"status": "queue_sufficient"}
        staged = stage(root, _commissioning_recovery=recovery)
        identifier = staged.get("packet_id")
        if identifier is None: return staged
        with closing(connect(root)) as db:
            _control(root, db, "pilot_running", authorization, pilot_id=identifier,
                     expected_state=expected_state, expected_control=inherited_control)
        try:
            result = run_pending(root, _pilot=True, _recovery=recovery)
        except BaseException:
            hold(root, "pilot_interrupted")
            raise
        with closing(connect(root)) as db:
            if activation_status(root)["state"] == "held":
                pass  # A concurrent operator or incident hold dominates success.
            elif result["status"] in {"accepted_metadata_plan", "reviewed_no_action"}:
                _control(root, db, "pilot_passed", authorization, pilot_id=identifier, expected_state="pilot_running")
            else:
                _control(root, db, "held", authorization, pilot_id=identifier, reason="pilot_not_accepted:" + result["status"], expected_state="pilot_running")
        return {**result, "activation": activation_status(root)["state"], "scientific_approval": False}


def activate(root, authorization):
    """Activate only the successful unchanged pilot; never refresh a stale plan."""
    from . import health
    root = Path(root).resolve()
    _authorization(authorization)
    runner.verify_snapshot(root, require_execution=True)
    with runner.exclusive(root / "cycle.lock") as cycle_lock, runner.exclusive(root / "review.lock") as lock:
        if cycle_lock is None or lock is None: return {"status": "busy"}
        control = activation_status(root)
        if control["state"] == "active": return {"status": "active", "duplicate": True}
        if control["state"] != "pilot_passed": raise ValueError("successful review pilot required")
        if review_transport.production_admission(root)["status"] != "ready": raise ValueError("review transport not commissioned")
        if not health.probe(root)["healthy"]: raise ValueError("host health deferred")
        with closing(connect(root)) as db:
            row, packet = _row(db, control["pilot_id"])
            current = guard(root)
            bound = row["bound_at"] if row["bound_at"] is not None else row["created"]
            if (current["paused"] or current["hold"] or not current["released"]
                    or current != json.loads(row["guard"]) or time.time() - bound > POLICY["maximum_packet_age_seconds"]
                    or time.time() < bound or review_packet.build_packet(root)["packet_id"] != row["id"]):
                raise ValueError("pilot evidence or guard changed before activation")
            validate_response(row["response"].encode(), packet)
            result = _control(root, db, "active", authorization, pilot_id=row["id"], expected_state="pilot_passed")
        return {"status": "active", "pilot_id": result["pilot_id"], "scientific_approval": False}


def ids(packet, kind):
    return {e["id"] for e in packet["content"]["evidence"] if e["kind"] == kind}


def trigger(packet, previous, now):
    if previous is None:
        return "initial_evidence" if ids(packet, "verified_metadata") or ids(packet, "project_finding") else None
    old = json.loads(previous["packet"])
    if old["packet_id"] == packet["packet_id"]:
        return None
    elapsed = now - previous["created"]
    if elapsed < POLICY["minimum_interval_seconds"]:
        return None
    if ids(old, "project_finding") != ids(packet, "project_finding"):
        return "changed_research_context"
    for field in ("streams", "negative_events", "integrity_exclusions"):
        if old["content"].get(field) != packet["content"].get(field):
            return "changed_research_context"
    added = len(ids(packet, "verified_metadata") - ids(old, "verified_metadata"))
    if added >= POLICY["new_metadata_threshold"]:
        return "verified_metadata_batch"
    # A weekly review requires changed evidence; an idle timer is never a trigger.
    if elapsed >= POLICY["weekly_interval_seconds"]:
        return "weekly_changed_evidence"
    return None


def output_schema():
    text = {"type": "string", "minLength": 1, "maxLength": 1600}
    citations = {"type": "array", "minItems": 1, "maxItems": 12, "uniqueItems": True,
                 "items": {"type": "string", "maxLength": 90}}
    def obj(properties):
        return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    return obj({
        "packet_id": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
        "classification": {"type": "string", "const": "research_planning_proposal"},
        "synthesis": text,
        "assessments": {"type": "array", "minItems": 5, "maxItems": 5, "items": obj({
            "stream": {"type": "string", "enum": list(STREAMS)},
            "disposition": {"type": "string", "enum": list(DISPOSITIONS)},
            "summary": text, "evidence_ids": citations,
            "unknowns": {"type": "array", "minItems": 1, "maxItems": 8, "items": text}})},
        "next_actions": {"type": "array", "maxItems": 3, "items": obj({
            "candidate_id": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
            "rationale": text, "evidence_ids": citations})},
        "none_reason": {"anyOf": [text, {"type": "null"}]},
        "reserved_decisions": {"type": "array", "maxItems": 5, "items": obj({
            "stream": {"type": "string", "enum": list(STREAMS)},
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "question": text, "evidence_ids": citations})},
    })


def wire_schema(packet=None):
    """Provider-core schema with explicit application rules and packet identities.

    This constrains choices without selecting a scientific conclusion. Array
    uniqueness and cross-field rules still require the unchanged local validator.
    A locally valid schema is not proof of provider acceptance.
    """
    keep = {"type", "properties", "required", "additionalProperties", "items", "enum", "anyOf"}

    def convert(node):
        result = {}
        for key, value in node.items():
            if key == "properties":
                result[key] = {name: convert(child) for name, child in value.items()}
            elif key == "items": result[key] = convert(value)
            elif key == "anyOf": result[key] = [convert(child) for child in value]
            elif key in keep: result[key] = value
            elif key == "const": result["enum"] = [value]
        constraints = {key: value for key, value in node.items() if key not in keep and key != "const"}
        if constraints:
            result["description"] = "Application validation also requires: " + json.dumps(constraints, sort_keys=True)
        return result

    def clone(value):
        return json.loads(json.dumps(value))

    schema = convert(output_schema())
    fields = schema["properties"]
    schema["description"] = review_transport.RESPONSE_CONTRACT
    fields["assessments"]["description"] = (
        "Exactly five rows: one each for PCR-001, PCR-002, PCR-003, PCR-004 and PCR-005. No duplicate or "
        "missing streams. hold, reserved_decision and complete_existing_scope permit no selected action "
        "for that stream; selecting any candidate requires continue_metadata. A reserved_decision "
        "requires a same-stream concrete reserved_decisions question."
    )
    fields["next_actions"]["description"] = (
        "Rank zero to three DISTINCT candidate IDs from the packet. Each selected candidate requires "
        "continue_metadata in its stream assessment. Cite the candidate's exact evidence_id, not its "
        "candidate_id and not merely the stream baseline. Return [] when no eligible candidate is justified."
    )
    fields["none_reason"]["description"] = (
        "Exactly JSON null when next_actions contains any action. When next_actions is [], give a "
        "nonempty, trimmed, single-line explanation of at most 1600 characters; null is then invalid."
    )
    fields["reserved_decisions"]["description"] = (
        "Zero to five concrete human decision questions, each using a registered category and 1-12 "
        "distinct same-stream evidence IDs. Include at least one question for every assessment whose "
        "disposition is reserved_decision. No question opens a scientific gate or permits a new method."
    )
    if packet is None:
        return schema
    if (type(packet) is not dict or type(packet.get("content")) is not dict
            or packet.get("packet_id") != key_for(packet["content"])):
        raise ValueError("invalid review packet for schema")
    content = packet["content"]
    citations = {stream: sorted({row["id"] for collection in
                ("evidence", "negative_events", "coverage", "failures", "integrity_exclusions")
                for row in content.get(collection, []) if row.get("stream") == stream})
                for stream in STREAMS}
    if any(not references for references in citations.values()):
        raise ValueError("review schema requires evidence for every stream")
    fields["packet_id"]["enum"] = [packet["packet_id"]]
    for field in ("assessments", "reserved_decisions"):
        template = fields[field]["items"]
        branches = []
        for stream in STREAMS:
            branch = clone(template)
            properties = branch["properties"]
            properties["stream"]["enum"] = [stream]
            properties["evidence_ids"]["items"]["enum"] = citations[stream]
            properties["evidence_ids"]["description"] = (
                "Choose 1-12 DISTINCT IDs from this stream's enum. Copy each complete ID exactly."
            )
            if field == "assessments":
                properties["disposition"]["enum"] = [x for x in DISPOSITIONS
                    if x != "complete_existing_scope" or stream == "PCR-005"]
                properties["unknowns"]["description"] = "One to eight nonempty, concise genuine uncertainties; do not omit uncertainty even for PCR-005."
            branches.append(branch)
        fields[field]["items"] = {"anyOf": branches}
    candidates = content.get("candidates", [])
    if candidates:
        template = fields["next_actions"]["items"]
        branches = []
        for candidate in candidates:
            stream = candidate["stream"]
            if stream not in citations or candidate["evidence_id"] not in citations[stream]:
                raise ValueError("review schema candidate evidence mismatch")
            branch = clone(template)
            properties = branch["properties"]
            properties["candidate_id"]["enum"] = [candidate["id"]]
            # A single exact citation is sufficient for this action. Additional
            # supporting same-stream citations may appear in its assessment.
            properties["evidence_ids"]["items"]["enum"] = [candidate["evidence_id"]]
            properties["evidence_ids"]["description"] = "Return exactly one element: the sole offered evidence ID. Do not repeat it."
            branch["description"] = (
                "This candidate belongs to " + stream + ". Selecting it REQUIRES that stream's "
                "assessment disposition to be continue_metadata and none_reason to be JSON null."
            )
            branches.append(branch)
        fields["next_actions"]["items"] = {"anyOf": branches}
    else:
        fields["next_actions"]["description"] = "The packet has NO eligible candidates. Return [] and a nonempty none_reason."
    return schema


def _exact(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError("unexpected review fields")


def _text(value):
    if type(value) is not str or not 1 <= len(value) <= 1600 or value != value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError("invalid bounded review text")


def validate_response(raw, packet):
    if type(raw) is not bytes or len(raw) > POLICY["maximum_response_bytes"]:
        raise ValueError("review response exceeds bounds")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=invalid_number)
    except (RecursionError, UnicodeError) as error:
        raise ValueError("invalid review JSON encoding or nesting") from error
    _exact(value, ("packet_id", "classification", "synthesis", "assessments", "next_actions", "none_reason", "reserved_decisions"))
    if value["packet_id"] != packet["packet_id"] or value["classification"] != "research_planning_proposal":
        raise ValueError("review identity or classification mismatch")
    _text(value["synthesis"])
    evidence = {e["id"]: e for collection in ("evidence", "negative_events", "coverage", "failures", "integrity_exclusions")
                for e in packet["content"].get(collection, [])}
    candidates = {c["id"]: c for c in packet["content"]["candidates"]}
    def cited(references, stream):
        if type(references) is not list or not 1 <= len(references) <= 12 or any(type(x) is not str for x in references) or len(set(references)) != len(references):
            raise ValueError("invalid evidence citations")
        if any(x not in evidence or evidence[x]["stream"] != stream for x in references):
            raise ValueError("unknown or cross-stream evidence citation")
    if type(value["assessments"]) is not list or len(value["assessments"]) != 5:
        raise ValueError("all five streams must be assessed")
    assessed = {}
    for row in value["assessments"]:
        _exact(row, ("stream", "disposition", "summary", "evidence_ids", "unknowns"))
        stream = row["stream"]
        if stream not in STREAMS or stream in assessed or row["disposition"] not in DISPOSITIONS:
            raise ValueError("invalid stream assessment")
        if row["disposition"] == "complete_existing_scope" and stream != "PCR-005":
            raise ValueError("metadata review cannot complete a biological stream")
        _text(row["summary"]); cited(row["evidence_ids"], stream)
        if type(row["unknowns"]) is not list or not 1 <= len(row["unknowns"]) <= 8:
            raise ValueError("retain uncertainties in every assessment")
        for unknown in row["unknowns"]: _text(unknown)
        assessed[stream] = row
    actions = value["next_actions"]
    if type(actions) is not list or len(actions) > 3:
        raise ValueError("invalid ranked actions")
    selected = set()
    for row in actions:
        _exact(row, ("candidate_id", "rationale", "evidence_ids"))
        candidate_id = row["candidate_id"]
        if type(candidate_id) is not str or candidate_id not in candidates or candidate_id in selected:
            raise ValueError("unregistered or duplicate metadata candidate")
        candidate = candidates[candidate_id]
        if assessed[candidate["stream"]]["disposition"] != "continue_metadata":
            raise ValueError("action conflicts with stream disposition")
        _text(row["rationale"]); cited(row["evidence_ids"], candidate["stream"])
        if candidate["evidence_id"] not in row["evidence_ids"]:
            raise ValueError("action must cite its exact acquired metadata")
        selected.add(candidate_id)
    if actions:
        if value["none_reason"] is not None: raise ValueError("contradictory no-action reason")
    else: _text(value["none_reason"])
    decisions = value["reserved_decisions"]
    if type(decisions) is not list or len(decisions) > 5: raise ValueError("invalid reserved decisions")
    for row in decisions:
        _exact(row, ("stream", "category", "question", "evidence_ids"))
        if row["stream"] not in STREAMS or row["category"] not in CATEGORIES:
            raise ValueError("unregistered reserved decision")
        _text(row["question"]); cited(row["evidence_ids"], row["stream"])
    reserved_streams = {r["stream"] for r in decisions}
    if any(r["disposition"] == "reserved_decision" and s not in reserved_streams for s, r in assessed.items()):
        raise ValueError("reserved disposition needs a concrete decision question")
    return value


def _row(db, identifier):
    row = db.execute("SELECT * FROM research_reviews WHERE id=?", (identifier,)).fetchone()
    if row is None: raise ValueError("unknown review packet")
    packet = json.loads(row["packet"])
    if packet["packet_id"] != identifier or key_for(packet["content"]) != identifier:
        raise ValueError("stored review packet changed")
    return row, packet


def stage(root, *, now=None, _commissioning_recovery=False):
    """Produce actionable review requests, never fabricate a model assessment."""
    root = Path(root).resolve()
    if policy(root) is None: return {"status": "not_installed"}
    now = time.time() if now is None else now
    with runner.exclusive(root / "review.lock") as lock:
        if lock is None: return {"status": "busy"}
        current_guard = guard(root)
        if current_guard["paused"] or current_guard["hold"]: return {"status": "paused"}
        packet = review_packet.build_packet(root, now=now)
        with closing(connect(root)) as db, db:
            old = db.execute("SELECT * FROM research_reviews ORDER BY created DESC,id DESC LIMIT 1").fetchone()
            existing = db.execute("SELECT * FROM research_reviews WHERE id=?", (packet["packet_id"],)).fetchone()
            if existing:
                if _commissioning_recovery:
                    if existing["response"] is not None or db.execute("SELECT 1 FROM research_review_attempts WHERE review_id=?", (packet["packet_id"],)).fetchone():
                        raise ValueError("commissioning recovery request already consumed")
                    db.execute("UPDATE research_reviews SET reason='commissioning_recovery' WHERE id=?", (packet["packet_id"],))
                # Refresh only an unattempted request against identical evidence.
                # Preserve its original packet and every binding; this creates no
                # new review identity, model attempt, or retry of a consumed turn.
                bound = existing["bound_at"] if existing["bound_at"] is not None else existing["created"]
                if (existing["status"] == "blocked_capabilities" and existing["response"] is None
                        and not db.execute("SELECT 1 FROM research_review_attempts WHERE review_id=?", (packet["packet_id"],)).fetchone()
                        and (now-bound > POLICY["maximum_packet_age_seconds"] or canonical(current_guard).decode() != existing["guard"])):
                    db.execute("INSERT INTO research_review_bindings VALUES(?,?,?)", (packet["packet_id"], now, canonical(current_guard).decode()))
                    db.execute("UPDATE research_reviews SET bound_at=?,guard=? WHERE id=?", (now, canonical(current_guard).decode(), packet["packet_id"]))
                return {"status": "unchanged", "packet_id": packet["packet_id"]}
            reason = "commissioning_recovery" if _commissioning_recovery else trigger(packet, old, now)
            if reason is None: return {"status": "not_due"}
            gate = review_transport.production_admission(root)
            # Staging alone grants no production or scientific authority.
            state = "blocked_capabilities"
            db.execute("INSERT INTO research_reviews(id,packet,created,status,reason,guard,bound_at) VALUES(?,?,?,?,?,?,?)",
                       (packet["packet_id"], canonical(packet).decode(), now, state, reason, canonical(current_guard).decode(), now))
            db.execute("INSERT INTO research_review_bindings VALUES(?,?,?)", (packet["packet_id"], now, canonical(current_guard).decode()))
        folder = root / "reviews" / packet["packet_id"]
        atomic(folder / "evidence.json", packet)
        atomic(folder / "output-schema.json", output_schema())
        atomic(folder / "wire-schema.json", wire_schema(packet))
        return {"status": state, "packet_id": packet["packet_id"], "trigger": reason, "model_calls": 0, "capability_gate": gate}


def _accept(root, db, identifier, raw, origin, now):
    row, packet = _row(db, identifier)
    if row["response"] is not None:
        if row["response"] == raw.decode("utf-8") and row["origin"] == origin:
            return {"status": row["status"], "packet_id": identifier, "duplicate": True}
        raise ValueError("a review response already exists")
    if row["status"] not in {"blocked_capabilities", "attempt_reserved"}:
        raise ValueError("review is terminal or unavailable")
    bound = row["bound_at"] if row["bound_at"] is not None else row["created"]
    if now - bound > POLICY["maximum_packet_age_seconds"] or now < bound:
        raise ValueError("review packet expired")
    if guard(root) != json.loads(row["guard"]) or review_packet.build_packet(root, now=now)["packet_id"] != identifier:
        raise ValueError("review evidence or admission guard changed")
    proposal = validate_response(raw, packet)
    state = "accepted_metadata_plan" if proposal["next_actions"] else "reviewed_no_action"
    with db:
        db.execute("UPDATE research_reviews SET response=?,origin=?,status=? WHERE id=?",
                   (raw.decode("utf-8"), origin, state, identifier))
    report_saved = True
    try:
        atomic(root / "reviews" / identifier / "proposal.json", {"proposal": proposal, "origin": origin, "scientific_approval": False, "validation": "structural and citation identity only"})
    except OSError:
        report_saved = False  # SQLite is authoritative; never retry a successful turn for an export failure.
    return {"status": state, "packet_id": identifier, "origin": origin, "proposal_file_saved": report_saved,
            "validation": "schema, citation identity and permitted action only; prose entailment is not independently proven",
            "reserved_decisions": len(proposal["reserved_decisions"]), "model_calls": 0}


def import_review(root, identifier, raw, *, now=None):
    """Explicit interactive import is not an unattended model call or scientific approval."""
    root = Path(root).resolve()
    if policy(root) is None: raise ValueError("review stage not installed")
    now = time.time() if now is None else now
    with runner.exclusive(root / "review.lock") as lock:
        if lock is None: return {"status": "busy"}
        with closing(connect(root)) as db:
            return _accept(root, db, identifier, raw, "interactive_import", now)


def exercise_fixture(root, identifier, raw, *, now=None, failure=None):
    """Synthetic reservation/response accounting, never a production transport."""
    root = Path(root).resolve()
    if read(root / "config.json")["mode"] != "fixture": raise ValueError("fixture runtime required")
    if policy(root) is None: raise ValueError("review stage not installed")
    now = time.time() if now is None else now
    if type(now) not in (int, float) or not math.isfinite(now): raise ValueError("invalid fixture clock")
    with runner.exclusive(root / "review.lock") as lock:
        if lock is None: return {"status": "busy"}
        with closing(connect(root)) as db:
            db.execute("BEGIN IMMEDIATE")
            row, _ = _row(db, identifier)
            daily = db.execute("SELECT count(*) FROM research_review_attempts WHERE started>?", (now-86400,)).fetchone()[0]
            weekly = db.execute("SELECT count(*) FROM research_review_attempts WHERE started>?", (now-604800,)).fetchone()[0]
            if row["response"] is not None or row["status"] != "blocked_capabilities" or daily >= 1 or weekly >= 3 or db.execute("SELECT 1 FROM research_review_attempts WHERE outcome='reserved'").fetchone():
                db.rollback(); return {"status": "not_admitted"}
            db.execute("INSERT INTO research_review_attempts(review_id,started,deadline,outcome,kind) VALUES(?,?,?,'reserved','fixture')", (identifier, now, now+300))
            db.execute("UPDATE research_reviews SET status='attempt_reserved' WHERE id=?", (identifier,)); db.commit()
            try:
                if failure: raise TimeoutError("synthetic failure")
                result = _accept(root, db, identifier, raw, "fixture", now)
            except (ValueError, TypeError, UnicodeError, TimeoutError) as error:
                with db:
                    db.execute("UPDATE research_review_attempts SET outcome=? WHERE review_id=?", (type(error).__name__, identifier))
                    db.execute("UPDATE research_reviews SET status='rejected',reason=? WHERE id=?", (type(error).__name__, identifier))
                return {"status": "rejected", "reason": type(error).__name__, "fixture_attempts": 1, "model_calls": 0}
            with db: db.execute("UPDATE research_review_attempts SET outcome='accepted' WHERE review_id=?", (identifier,))
            return {**result, "fixture_attempts": 1}


def assignment(candidate):
    return {"schema_version": 1, "assignment_type": "source_qualification", "protocol_version": "source-qualification-v1",
            "question_id": "source-qualification-v1:" + candidate["stream"] + ":" + candidate["source_id"],
            "question": candidate["question"], "stream": candidate["stream"],
            "inputs": [{"role": "primary", "source_id": candidate["source_id"], "sha256": candidate["blob_sha"],
                        "size_bytes": candidate["bytes"], "format": candidate["format"]}]}


def _apply_pending(root, *, now=None):
    """Called under the standing cycle lock; admits at most one existing metadata identity."""
    root = Path(root).resolve()
    if policy(root) is None: return {"status": "not_installed"}
    now = time.time() if now is None else now
    with runner.exclusive(root / "review.lock") as lock:
        if lock is None: return {"status": "busy"}
        with closing(connect(root)) as db:
            row = db.execute("SELECT * FROM research_reviews WHERE status IN ('accepted_metadata_plan','applying') ORDER BY created,id LIMIT 1").fetchone()
            if row is None: return {"status": "no_plan"}
            identifier = row["id"]
            control_state = activation_status(root)["state"]
            if control_state == "held" or (row["origin"] == "production_model" and control_state != "active"):
                return {"status": "review_lane_held"}
            row, packet = _row(db, identifier)
            current_guard = guard(root)
            if current_guard["paused"] or current_guard["hold"] or not current_guard["released"]:
                return {"status": "paused"}
            bound = row["bound_at"] if row["bound_at"] is not None else row["created"]
            proposal = validate_response(row["response"].encode(), packet)
            candidate = next(c for c in packet["content"]["candidates"] if c["id"] == proposal["next_actions"][0]["candidate_id"])
            prepared = admission.prepare(root, assignment(candidate))
            # locked_at participates in job identity; record the exact returned key
            # after admission, and recover an interrupted boundary via the immutable scientific key.
            with closing(ledger.connect(root)) as jobs:
                existing = jobs.execute("SELECT key,spec,state FROM jobs WHERE json_extract(spec,'$.scientific_key')=?", (prepared["scientific_key"],)).fetchone()
                pending = jobs.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','running')").fetchone()[0]
            if row["status"] == "applying" and existing:
                manifest = admission.locked_manifest(root, root / "admissions" / (prepared["scientific_key"] + ".json"))
                expected = admission.job_spec(manifest)
                if json.loads(existing["spec"]) != expected or existing["key"] != key_for(expected):
                    raise ValueError("interrupted review admission changed")
                receipt = {"key": existing["key"], "scientific_key": prepared["scientific_key"], "state": existing["state"], "enqueued": False, "recovered": True}
            else:
                if current_guard != json.loads(row["guard"]) or now < bound or now-bound > POLICY["maximum_packet_age_seconds"] or review_packet.build_packet(root, now=now)["packet_id"] != identifier:
                    with db: db.execute("UPDATE research_reviews SET status='superseded',reason='changed_evidence_or_guard' WHERE id=?", (identifier,))
                    return {"status": "superseded", "packet_id": identifier}
                if pending >= 2: return {"status": "queue_sufficient"}
                with db: db.execute("UPDATE research_reviews SET status='applying' WHERE id=?", (identifier,))
                receipt = admission.admit_assignment(root, assignment(candidate))
            with db:
                db.execute("UPDATE sources SET state='admitted',job_key=?,next_action=? WHERE key=? AND blob_sha=?", (receipt["key"], "Await independent metadata verification; scientific suitability remains separately gated", candidate["id"], candidate["blob_sha"]))
                db.execute("UPDATE research_reviews SET status='applied',job_key=?,receipt=? WHERE id=?", (receipt["key"], canonical(receipt).decode(), identifier))
            return {"status": "applied", "packet_id": identifier, "selected_admission": receipt,
                    "execution_order": "existing frozen job priorities; this is not a promise of the next executed job"}


def status(root):
    root = Path(root).resolve()
    gate = review_transport.production_admission(root)
    if policy(root) is None: return {"status": "not_installed", "capability_gate": gate}
    with closing(sqlite3.connect((root / "programme.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='research_reviews'").fetchone():
            return {"status": "awaiting_evidence", "capability_gate": gate, "model_calls": 0}
        rows = [dict(r) for r in db.execute("SELECT id,created,status,reason,origin,job_key FROM research_reviews ORDER BY created DESC LIMIT 5")]
        latest = db.execute("SELECT id,packet,response,origin FROM research_reviews WHERE response IS NOT NULL ORDER BY created DESC LIMIT 1").fetchone()
        synthesis = None
        if latest:
            proposal = validate_response(latest["response"].encode(), json.loads(latest["packet"]))
            synthesis = {"packet_id": latest["id"], "origin": latest["origin"], "proposal": proposal,
                         "scientific_approval": False, "validation": "structural and citation identity only"}
        counts = dict(db.execute("SELECT status,count(*) FROM research_reviews GROUP BY status"))
        attempts = db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='fixture'").fetchone()[0]
        production = db.execute("SELECT count(*) FROM research_review_attempts WHERE kind='production'").fetchone()[0]
    return {"status": rows[0]["status"] if rows else "awaiting_evidence", "recent": rows, "counts": counts,
            "latest_synthesis": synthesis, "fixture_attempts": attempts, "production_attempts_reserved": production,
            "model_calls": attempt_counts(root)["dispatch_attempts"], "attempt_counts": attempt_counts(root),
            "purpose_counts": purpose_counts(root),
            "activation": activation_status(root), "capability_gate": gate,
            "scope": POLICY["scope"]}


def model_status(root):
    control = activation_status(root)
    gate = review_transport.production_admission(root)
    counts = attempt_counts(root)
    return {"state": "active" if control["state"] == "active" and gate["status"] == "ready" else "paused",
            "activation": control["state"], "reason": control.get("reason") or gate["status"],
            "model": POLICY["model"], "effort": POLICY["reasoning_effort"], "tier": POLICY["service_tier"],
            "subscription_reserve": None, "model_calls": counts["dispatch_attempts"],
            "attempt_counts": counts, "purpose_counts": purpose_counts(root),
            "checked_at": time.time(), "scientific_approval": False}


def run_pending(root, *, now=None, _pilot=False, _recovery=False):
    """Reserve before dispatch; only the commissioned lane or one pilot can run."""
    root = Path(root).resolve()
    if _recovery and not _pilot: raise ValueError("recovery is a commissioning-only allowance")
    if policy(root) is None: return {"status": "not_installed"}
    gate = review_transport.production_admission(root)
    if gate["status"] != "ready":
        return {"status": "blocked_capabilities", "model_calls": 0, "capability_gate": gate}
    if read(root / "config.json")["mode"] != "real":
        raise ValueError("real review transport cannot run in a fixture")
    runner.verify_snapshot(root, require_execution=True)
    control = activation_status(root)
    if control["state"] != ("pilot_running" if _pilot else "active"):
        return {"status": "review_lane_held", "activation": control["state"], "model_calls": 0}
    from . import health
    if not health.probe(root)["healthy"]:
        return {"status": "operationally_deferred", "model_calls": 0}
    now = time.time() if now is None else now
    with runner.exclusive(root / "review.lock") as lock:
        if lock is None: return {"status": "busy", "model_calls": 0}
        with closing(connect(root)) as db:
            db.execute("BEGIN IMMEDIATE")
            # Reconcile abandoned reservations even when no new evidence is due.
            db.execute("UPDATE research_reviews SET status='interrupted' WHERE id IN (SELECT review_id FROM research_review_attempts WHERE outcome='reserved' AND deadline<=?)", (now,))
            db.execute("UPDATE research_review_attempts SET outcome='interrupted' WHERE outcome='reserved' AND deadline<=?", (now,))
            if _pilot:
                row = db.execute("SELECT * FROM research_reviews WHERE status='blocked_capabilities' AND id=?", (control.get("pilot_id"),)).fetchone()
            else:
                row = db.execute("SELECT * FROM research_reviews WHERE status='blocked_capabilities' ORDER BY created DESC LIMIT 1").fetchone()
            if row is None:
                db.commit(); return {"status": "no_pending_review", "model_calls": 0}
            identifier = row["id"]
            if _pilot and identifier != control.get("pilot_id"):
                db.rollback(); return {"status": "pilot_identity_changed", "model_calls": 0}
            _, packet = _row(db, identifier)
            current = guard(root)
            bound = row["bound_at"] if row["bound_at"] is not None else row["created"]
            if current != json.loads(row["guard"]) or current["paused"] or current["hold"] or not current["released"] or now-bound > POLICY["maximum_packet_age_seconds"] or now < bound or review_packet.build_packet(root, now=now)["packet_id"] != identifier:
                db.execute("UPDATE research_reviews SET status='superseded' WHERE id=?", (identifier,)); db.commit()
                return {"status": "superseded", "model_calls": 0}
            purpose, authorization_id = ("initial_commissioning" if _pilot else "routine"), None
            if _recovery:
                binding = _recovery_binding(root, control["authorization"], db)
                purpose, authorization_id = "commissioning_recovery", binding["authorization_id"]
            daily, weekly = _routine_budget(db, now)
            if ((not _pilot and (daily >= POLICY["maximum_attempts_per_day"] or weekly >= POLICY["maximum_attempts_per_week"]))
                    or db.execute("SELECT 1 FROM research_review_attempts WHERE outcome='reserved'").fetchone()
                    or db.execute("SELECT 1 FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()):
                db.commit(); return {"status": "attempt_budget_exhausted", "model_calls": 0}
            db.execute("INSERT INTO research_review_attempts(review_id,started,deadline,outcome,kind,purpose,authorization_id) VALUES(?,?,?,'reserved','production',?,?)", (identifier, now, now+300, purpose, authorization_id))
            db.execute("UPDATE research_reviews SET status='attempt_reserved' WHERE id=?", (identifier,)); db.commit()
            def dispatched(receipt):
                checkpoint()
                with db:
                    db.execute("UPDATE research_review_attempts SET dispatch_started=?,transport_receipt=? WHERE review_id=? AND dispatch_started IS NULL", (time.time(), canonical({"dispatch": receipt}).decode(), identifier))

            def completed(receipt):
                prior = db.execute("SELECT transport_receipt,dispatch_started FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()
                if prior["dispatch_started"] is None: raise ValueError("completion without dispatch boundary")
                saved = json.loads(prior["transport_receipt"])
                saved["completion"] = receipt
                with db:
                    db.execute("UPDATE research_review_attempts SET completed=?,transport_receipt=? WHERE review_id=? AND completed IS NULL", (time.time(), canonical(saved).decode(), identifier))

            def checkpoint():
                if activation_status(root)["state"] != ("pilot_running" if _pilot else "active") or guard(root) != current:
                    raise ValueError("review admission guard changed during turn")
                if not health.probe(root)["healthy"]:
                    hold(root, "host_health_during_review")
                    raise ValueError("host health changed during review")

            response_retention = {}
            try:
                raw = review_transport.propose(root, packet, wire_schema(packet), timeout=300,
                                               on_dispatch=dispatched, on_complete=completed,
                                               on_checkpoint=checkpoint)
                response_retention = _retain_private_response(root, identifier, raw)
                record = db.execute("SELECT dispatch_started,completed FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()
                if record["dispatch_started"] is None or record["completed"] is None:
                    raise ValueError("transport completion receipt absent")
                if activation_status(root)["state"] != ("pilot_running" if _pilot else "active"):
                    raise ValueError("review held during turn")
                result = _accept(root, db, identifier, raw, "production_model", time.time())
            except (ValueError, OSError, TypeError, UnicodeError, TimeoutError) as error:
                diagnostic = review_transport.safe_diagnostic(error)
                with db:
                    db.execute("UPDATE research_review_attempts SET outcome=?,failure_diagnostic=? WHERE review_id=?", (type(error).__name__, canonical(diagnostic).decode(), identifier))
                    db.execute("UPDATE research_reviews SET status='rejected',reason=? WHERE id=?", (type(error).__name__, identifier))
                if getattr(error, "incident", False) or getattr(error, "hold_required", False):
                    hold(root, "transport_incident:" + diagnostic["code"])
                attempted = db.execute("SELECT dispatch_started IS NOT NULL FROM research_review_attempts WHERE review_id=?", (identifier,)).fetchone()[0]
                return {"status": "rejected", "reason": type(error).__name__, "attempts_reserved": 1,
                        "model_calls": int(attempted), "diagnostic": diagnostic,
                        **response_retention,
                        **_retain_private_failure(root, identifier, error)}
            with db: db.execute("UPDATE research_review_attempts SET outcome='accepted' WHERE review_id=?", (identifier,))
            return {**result, "model_calls": 1, "attempts_reserved": 1, **response_retention}


def apply_pending(root, *, now=None):
    """A defective optional plan is quarantined; ambiguous writes are reconciled."""
    try:
        return _apply_pending(root, now=now)
    except (ValueError, OSError, KeyError, TypeError, sqlite3.DatabaseError) as error:
        root = Path(root).resolve()
        with runner.exclusive(root / "review.lock") as lock:
            if lock is None: return {"status": "busy"}
            with closing(connect(root)) as db, db:
                row = db.execute("SELECT id,status FROM research_reviews WHERE status IN ('accepted_metadata_plan','applying') ORDER BY created,id LIMIT 1").fetchone()
                if row and row["status"] == "applying":
                    db.execute("UPDATE research_reviews SET reason=? WHERE id=?", ("reconciliation_pending:"+type(error).__name__, row["id"]))
                    return {"status": "reconciliation_pending", "reason": type(error).__name__, "model_calls": 0}
                if row:
                    db.execute("UPDATE research_reviews SET status='invalidated',reason=? WHERE id=?", (type(error).__name__, row["id"]))
        return {"status": "invalidated", "reason": type(error).__name__, "model_calls": 0}


def read_response(path):
    """Bound bytes before parsing; reject symlinks, special files and FIFOs."""
    return review_packet._bytes(Path(path).absolute(), POLICY["maximum_response_bytes"])
