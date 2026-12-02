"""Transfer an accepted metadata worker without inventing a scientific pilot.

A separate explicit receipt releases only the version-transfer pause. Historical
health/operator holds remain bound, and model review commissioning is separate.
"""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

from .common import atomic, digest, key_for, read

OLD_REVISION = "a2cccdd2c0c4c04b493a807fe486e858d25801b6"
FAILED_REVIEW_REVISION = "a6aafbafd30d4559780b4611af3b19495f873c14"
TRANSFER_PAUSE = "review_successor_transfer"
RECOVERY_KIND = "review-recovery-successor-v1"
RECOVERY_LIMIT = 3
SCIENTIFIC_FILES = ("protocols.json", "pdac/admission.py", "pdac/qualification.py", "pdac/jobs.py", "pdac/rna.py")


def _file(root, relative):
    path = root / relative
    if Path(relative).is_absolute() or ".." in Path(relative).parts or path.resolve() != path or not path.is_file():
        raise ValueError("unsafe inherited custody file")
    return path


def database_identity(root, name):
    path = _file(root, name)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("inherited ledger integrity")
        checksum = sha256()
        for line in db.iterdump(): checksum.update(line.encode() + b"\n")
        return checksum.hexdigest()


def settings(root):
    with closing(sqlite3.connect(_file(root, "jobs.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        return dict(db.execute("SELECT key,value FROM settings"))


def validate_inheritance(root, *, _seen=()):
    """Verify exact retained predecessor custody, never relax a scientific hold."""
    from . import runner, standing
    root = Path(root).resolve()
    if root in _seen or len(_seen) > RECOVERY_LIMIT:
        raise ValueError("invalid recovery successor chain")
    _seen = (*_seen, root)
    prep = read(_file(root, "review-preparation.json"))
    cfg = runner.verify_snapshot(root)
    if prep.get("kind") == RECOVERY_KIND:
        return _validate_recovery(root, prep, cfg, _seen)
    if (prep.get("schema_version") != 1 or prep.get("kind") != "review-successor-v1"
            or prep.get("status") != "prepared_paused" or prep.get("new_runtime") != str(root)
            or prep.get("new_revision") != cfg["source_revision"] or cfg.get("mode") != "real"
            or prep.get("new_config_sha256") != digest(root / "config.json")
            or prep.get("old_revision") != OLD_REVISION
            or prep.get("scientific_protocol_changed") is not False):
        raise ValueError("review transfer identity invalid")
    old = Path(prep["old_runtime"])
    if not old.is_absolute() or old.resolve() != old or old == root:
        raise ValueError("unsafe review predecessor")
    old_cfg = runner.verify_snapshot(old)
    if (old_cfg.get("source_revision") != OLD_REVISION or old_cfg.get("mode") != "real"
            or old_cfg.get("predecessor") != cfg.get("predecessor")
            or digest(old / "config.json") != prep["old_config_sha256"]):
        raise ValueError("accepted predecessor identity changed")
    expected_settings = transfer_settings(old, prep["old_settings_before"])
    if (prep["old_settings_before"].get("paused") != "0"
            or prep["old_settings_before"].get("pause_reason") != ""
            or prep["old_settings_before"].get("released") != "1"
            or prep["old_settings_before"].get("pilot_verified") != "1"
            or settings(old) != expected_settings):
        raise ValueError("review transfer cannot dispose of a scientific or operator hold")
    history = "review-predecessor/" + prep["old_config_sha256"]
    if set(prep["history_files"]) != {"config.json", "predecessor.json", "preparation.json", "commissioning.json", "cutover.json"}:
        raise ValueError("incomplete accepted worker history")
    for relative, expected in prep["history_files"].items():
        if digest(_file(old, relative)) != expected or digest(_file(root, history + "/" + relative)) != expected:
            raise ValueError("accepted worker history changed")
    accepted = read(old / "commissioning.json")
    if (accepted.get("schema_version") != 1 or accepted.get("status") != "accepted_paused" or accepted.get("source_revision") != OLD_REVISION
            or accepted.get("preparation_sha256") != digest(old / "preparation.json")
            or accepted.get("disposition_sha256") != key_for(accepted.get("disposition"))
            or accepted.get("cycle", {}).get("source_revision") != OLD_REVISION
            or accepted.get("cycle", {}).get("worker", {}).get("status") != "verified"
            or accepted.get("cycle", {}).get("worker", {}).get("post_health") is not True):
        raise ValueError("inherited scientific commissioning was not accepted")
    _validate_preservation(root, old, prep)
    return prep


def transfer_settings(old, before):
    result = dict(before, paused="1", pause_reason=TRANSFER_PAUSE)
    if (old / "snapshot/review-policy.json").is_file():
        result["review_pause_generation"] = str(int(before.get("review_pause_generation", "0")) + 1)
    return result


def _validate_preservation(root, old, prep):
    from . import runner, standing
    for relative in SCIENTIFIC_FILES:
        if (digest(_file(old, "snapshot/" + relative)) != prep["scientific_files"][relative]
                or digest(_file(root, "snapshot/" + relative)) != prep["scientific_files"][relative]):
            raise ValueError("review transfer changes a scientific executable or protocol")
    if set(prep["old_databases"]) != {"jobs.sqlite3", "programme.sqlite3"}:
        raise ValueError("both retained ledgers are required")
    for name, expected in prep["old_databases"].items():
        if database_identity(old, name) != expected:
            raise ValueError("retained worker ledger changed")
    for hold in prep["retained_holds"]:
        retained = Path(hold["root"])
        runner.verify_snapshot(retained)
        if (not retained.is_absolute() or retained.resolve() != retained
                or digest(_file(retained, "config.json")) != hold["config_sha256"]
                or settings(retained) != hold["settings"] or hold["settings"].get("paused") != "1"
                or database_identity(retained, "jobs.sqlite3") != hold["jobs_sha256"]):
            raise ValueError("historical scientific or operator hold changed")
        if "config.json" not in hold.get("files_sha256", {}):
            raise ValueError("historical marker custody missing")
        for relative, expected in hold["files_sha256"].items():
            if digest(_file(retained, relative)) != expected:
                raise ValueError("historical marker changed")
    if len(prep["retained_holds"]) != 3 or {h["settings"].get("pause_reason") for h in prep["retained_holds"]} != {"operator_pause", "postflight_health", "commissioning_failed"}:
        raise ValueError("complete historical hold chain required")
    for relative, expected in prep["preserved_files"].items():
        if digest(_file(old, relative)) != expected:
            raise ValueError("retained evidence changed")
        if relative.split("/", 1)[0] in {"inputs", "results", "admissions", "submissions", "recovery-predecessor", "review-predecessor", "reviews"}:
            if digest(_file(root, relative)) != expected:
                raise ValueError("successor immutable evidence changed")
    # Historical completed results and attempts remain exact; the queued metadata
    # identity may progress normally after the transfer and accepted review pilot.
    with closing(sqlite3.connect(_file(old, "jobs.sqlite3").as_uri()+"?mode=ro", uri=True)) as prior, closing(sqlite3.connect(_file(root, "jobs.sqlite3").as_uri()+"?mode=ro", uri=True)) as current:
        columns = "key,spec,state,attempts,max_attempts,output_hash"
        for row in prior.execute("SELECT " + columns + " FROM jobs"):
            live = current.execute("SELECT " + columns + " FROM jobs WHERE key=?", (row[0],)).fetchone()
            if live is None or (row[2] == "verified" and live != row) or live[:2] != row[:2] or live[4] != row[4] or live[3] < row[3]:
                raise ValueError("inherited job custody changed")
        for row in prior.execute("SELECT * FROM attempts"):
            if current.execute("SELECT * FROM attempts WHERE id=?", (row[0],)).fetchone() != row:
                raise ValueError("inherited attempt custody changed")
    standing.check_predecessor(root)
    return prep


def blocked_reason(root):
    try:
        prep = validate_inheritance(root)
        path = root / "review-upgrade-release.json"
        if not path.exists(): return "review_upgrade_not_released"
        release = read(_file(root, path.name))
        if (release.get("decision") != "release_review_successor_transfer_only"
                or release.get("authorized_by") != "Luke"
                or type(release.get("attestation")) is not str or len(release["attestation"].strip()) < 20
                or release.get("preparation_sha256") != digest(root / "review-preparation.json")
                or release.get("config_sha256") != prep["new_config_sha256"]
                or release.get("inherited_scientific_commissioning_sha256") != scientific_hash(prep)
                or release.get("health_verified") is not True):
            return "review_upgrade_release_invalid"
        return None
    except (OSError, ValueError, KeyError, TypeError, sqlite3.DatabaseError):
        return "review_upgrade_custody_invalid"


def release_upgrade(root, attestation):
    """Consume one explicit transfer disposition, with no job or model dispatch."""
    from . import runner, standing, health, ledger
    root = Path(root).resolve()
    runner.verify_snapshot(root, require_execution=True)
    if type(attestation) is not str or len(attestation.strip()) < 20:
        raise ValueError("explicit review upgrade authorization required")
    with standing.lifecycle_lock(), runner.exclusive(root / "cycle.lock") as lock:
        if lock is None: raise ValueError("successor cycle active")
        prep = validate_inheritance(root)
        if (root / "review-upgrade-release.json").exists():
            raise ValueError("transfer disposition already consumed")
        state = settings(root)
        if state.get("paused") != "1" or state.get("pause_reason") != TRANSFER_PAUSE:
            raise ValueError("only the exact transfer pause can be released")
        if (standing.launch_state(standing.LABEL, standing.schedule_arguments(root)) != "absent"
                or standing.schedule_path(standing.LABEL).exists()):
            raise ValueError("review pilot requires schedule absence")
        if not health.probe(root).get("healthy"):
            raise ValueError("review upgrade current health gate")
        receipt = {"schema_version": 1, "decision": "release_review_successor_transfer_only",
                   "authorized_by": "Luke", "attestation": attestation,
                   "preparation_sha256": digest(root / "review-preparation.json"),
                   "config_sha256": prep["new_config_sha256"],
                   "inherited_scientific_commissioning_sha256": scientific_hash(prep),
                   "health_verified": True, "observed_at": time.time(), "model_calls": 0}
        atomic(root / "review-upgrade-release.json", receipt)
        with closing(ledger.connect(root)) as db, db:
            db.execute("UPDATE settings SET value='0' WHERE key='paused'")
            db.execute("UPDATE settings SET value='' WHERE key='pause_reason'")
        return {"status": "released_for_review_pilot", "schedule_installed": False, "model_calls": 0}


def activation_evidence(root):
    from . import review, review_transport
    if blocked_reason(root): raise ValueError("review successor custody or transfer release incomplete")
    prep = validate_inheritance(root)
    activation = review.activation_status(root)
    if activation.get("state") != "active" or activation.get("config_sha256") != prep["new_config_sha256"]:
        raise ValueError("verified production review pilot and conditional activation required")
    if review_transport.production_admission(root).get("status") != "ready":
        raise ValueError("commissioned review transport changed before installation")
    old = Path(prep.get("scientific_runtime", prep["old_runtime"]))
    worker = read(old / "commissioning.json")["cycle"]["worker"]
    return {"kind": "inherited_scientific_custody_and_new_review_pilot",
            "worker_key": worker["key"], "scientific_source_revision": OLD_REVISION,
            "source_revision": prep["new_revision"], "review_activation": activation,
            "scientific_rerun": False}


def scientific_hash(prep):
    return prep.get("scientific_commissioning_sha256") or prep["history_files"]["commissioning.json"]


def failed_review(root):
    """Return exact terminal failed commissioning custody, without migration writes."""
    with closing(sqlite3.connect(_file(root, "programme.sqlite3").as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        control = db.execute("SELECT * FROM research_review_control WHERE singleton=1").fetchone()
        if (control is None or control["state"] != "held"
                or control["config_sha256"] != digest(root / "config.json")):
            raise ValueError("exact held failed commissioning control required")
        attempt = db.execute("SELECT * FROM research_review_attempts WHERE review_id=? AND kind='production'", (control["pilot_id"],)).fetchone()
        review = db.execute("SELECT * FROM research_reviews WHERE id=?", (control["pilot_id"],)).fetchone()
        if (attempt is None or attempt["outcome"] in {"reserved", "accepted"}
                or review is None or review["status"] not in {"rejected", "interrupted"}
                or db.execute("SELECT 1 FROM research_review_attempts WHERE outcome='reserved'").fetchone()):
            raise ValueError("terminal failed commissioning attempt required")
        reasons = {"pilot_not_accepted:rejected", "pilot_not_accepted:interrupted", "pilot_interrupted"}
        diagnostic = attempt["failure_diagnostic"] if "failure_diagnostic" in attempt.keys() else None
        if diagnostic is None:
            reasons.add("transport_incident:" + attempt["outcome"])  # Retained v5 format.
        elif type(control["reason"]) is str and control["reason"].startswith("transport_incident:"):
            from . import review_transport
            diagnostic = json.loads(diagnostic)
            classes = {cls.__name__: cls for cls in (review_transport.ReviewTransportHold, review_transport.ReviewTransportIncident)}
            cls = classes.get(attempt["outcome"])
            if cls is None or type(diagnostic) is not dict:
                raise ValueError("failed transport diagnostic invalid")
            error = cls(diagnostic.get("code"))
            for name in ("event_method", "native_error", "provider_detail"):
                if name in diagnostic: setattr(error, name, diagnostic[name])
            if review_transport.safe_diagnostic(error) != diagnostic or diagnostic.get("hold_required") is not True:
                raise ValueError("failed transport diagnostic binding changed")
            reasons.add("transport_incident:" + diagnostic["code"])
        if control["reason"] not in reasons:
            raise ValueError("unrelated review hold cannot be disposed by recovery")
        prior = db.execute("SELECT receipt FROM research_review_control_history ORDER BY id DESC LIMIT 1").fetchone()
        if prior is None or json.loads(prior["receipt"]) != {k: control[k] for k in control.keys() if k != "singleton"}:
            raise ValueError("failed control history missing or changed")
        return {"review_id": review["id"], "attempt_id": attempt["id"],
                "control_sha256": key_for(dict(control)), "attempt_sha256": key_for(dict(attempt)),
                "review_sha256": key_for(dict(review))}


def _preserve_review_rows(root, old):
    # New schemas may append purpose/accounting columns. Every original column,
    # row identity and value still has to survive the clone and all later work.
    tables = ("research_reviews", "research_review_attempts", "research_review_bindings", "research_review_control_history")
    with closing(sqlite3.connect(_file(old, "programme.sqlite3").as_uri()+"?mode=ro", uri=True)) as prior, closing(sqlite3.connect(_file(root, "programme.sqlite3").as_uri()+"?mode=ro", uri=True)) as current:
        for table in tables:
            columns = [row[1] for row in prior.execute("PRAGMA table_info(" + table + ")")]
            if not columns: raise ValueError("incomplete failed review history")
            fields = ",".join('"' + name + '"' for name in columns)
            for row in prior.execute("SELECT rowid," + fields + " FROM " + table):
                if current.execute("SELECT rowid," + fields + " FROM " + table + " WHERE rowid=?", (row[0],)).fetchone() != row:
                    raise ValueError("inherited review attempt or history changed")


def _validate_recovery(root, prep, cfg, seen):
    from . import runner
    if (prep.get("schema_version") != 1 or prep.get("status") != "prepared_paused"
            or prep.get("new_runtime") != str(root) or prep.get("new_revision") != cfg["source_revision"]
            or cfg.get("mode") != "real" or prep.get("new_config_sha256") != digest(root / "config.json")
            or prep.get("scientific_protocol_changed") is not False):
        raise ValueError("recovery successor identity invalid")
    old = Path(prep["old_runtime"])
    if not old.is_absolute() or old.resolve() != old or old == root:
        raise ValueError("unsafe recovery predecessor")
    old_cfg = runner.verify_snapshot(old)
    if (old_cfg["source_revision"] != prep["old_revision"] or old_cfg["source_revision"] == cfg["source_revision"]
            or old_cfg.get("mode") != "real" or old_cfg.get("predecessor") != cfg.get("predecessor")
            or digest(old / "config.json") != prep["old_config_sha256"]):
        raise ValueError("failed predecessor identity changed")
    previous = validate_inheritance(old, _seen=seen)
    # The previous science transfer was released explicitly, independently of
    # the failed model pilot; no inherited review hold is treated as approval.
    release = read(_file(old, "review-upgrade-release.json"))
    if (release.get("decision") != "release_review_successor_transfer_only"
            or release.get("preparation_sha256") != digest(old / "review-preparation.json")
            or release.get("config_sha256") != prep["old_config_sha256"]
            or release.get("inherited_scientific_commissioning_sha256") != scientific_hash(previous)
            or release.get("authorized_by") != "Luke" or release.get("health_verified") is not True):
        raise ValueError("previous scientific transfer release invalid")
    before = prep["old_settings_before"]
    if (before.get("paused") != "0" or before.get("pause_reason") != ""
            or before.get("released") != "1" or before.get("pilot_verified") != "1"
            or settings(old) != transfer_settings(old, before)):
        raise ValueError("recovery may only dispose of the version transfer pause")
    expected_history = {"config.json", "predecessor.json", "review-preparation.json", "review-upgrade-release.json", "review-transport-commissioning.json"}
    if set(prep["history_files"]) != expected_history:
        raise ValueError("incomplete failed review receipts")
    for name, checksum in prep["history_files"].items():
        if (digest(_file(old, name)) != checksum
                or digest(_file(root, "review-predecessor/" + prep["old_config_sha256"] + "/" + name)) != checksum):
            raise ValueError("failed review receipts changed")
    if (prep["scientific_runtime"] != previous.get("scientific_runtime", previous["old_runtime"])
            or prep["scientific_commissioning_sha256"] != scientific_hash(previous)
            or prep["retained_holds"] != previous["retained_holds"]
            or prep["failed_review"] != failed_review(old)):
        raise ValueError("failed review or scientific inheritance changed")
    authority = prep["recovery_authorization"]
    if previous["kind"] == RECOVERY_KIND:
        if authority != previous["recovery_authorization"]:
            raise ValueError("recovery authorization cannot reset across successors")
    elif (old_cfg["source_revision"] != FAILED_REVIEW_REVISION
            or authority.get("failed_runtime_config_sha256") != prep["old_config_sha256"]
            or authority.get("failed_review_id") != prep["failed_review"]["review_id"]
            or authority.get("failed_attempt_id") != prep["failed_review"]["attempt_id"]):
        raise ValueError("recovery must anchor the exact failed v5 pilot")
    identity = {k: v for k, v in authority.items() if k != "authorization_id"}
    if (authority.get("schema_version") != 1 or authority.get("authorized_by") != "Luke"
            or type(authority.get("attestation")) is not str or len(authority["attestation"].strip()) < 20
            or authority.get("maximum_recovery_dispatches") != RECOVERY_LIMIT
            or authority.get("authorization_id") != key_for(identity)):
        raise ValueError("bounded explicit recovery authorization invalid")
    _validate_preservation(root, old, prep)
    _preserve_review_rows(root, old)
    return prep


def recovery_authority(root):
    """Verified one-authorization envelope; this does not release a review hold."""
    root = Path(root).resolve()
    prep = validate_inheritance(root)
    if prep["kind"] != RECOVERY_KIND:
        raise ValueError("explicit recovery successor required")
    authority = prep["recovery_authorization"]
    return {**authority, "authorization_sha256": sha256(authority["attestation"].encode("utf-8")).hexdigest(),
            "authority_sha256": key_for(authority),
            "new_config_sha256": prep["new_config_sha256"], "new_source_revision": prep["new_revision"]}
