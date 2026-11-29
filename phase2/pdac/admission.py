"""Lock a reviewed assignment before adding its immutable spec to the ledger."""
from contextlib import closing, contextmanager
import datetime as dt
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from urllib.parse import parse_qs, quote, urlsplit

from . import ledger
from .common import atomic, digest, key_for, read
from .qualification import semantic_metadata, source_identity

SHA256 = re.compile(r"[0-9a-f]{64}")
ASSIGNMENT_FIELDS = {
    "schema_version", "assignment_type", "protocol_version", "question_id",
    "question", "stream", "inputs",
}
INPUT_FIELDS = {"role", "source_id", "format", "sha256", "size_bytes"}


class AlreadyCompletedControl(ValueError):
    """The successor must retain a completed predecessor control as history."""


def exact_fields(value, expected):
    return type(value) is dict and set(value) == expected


def valid_hash(value):
    return type(value) is str and SHA256.fullmatch(value) is not None


def read_input(root, entry):
    """Read only a pinned bounded blob under this runtime's input directory."""
    checksum, size = entry["sha256"], entry["size_bytes"]
    if not valid_hash(checksum) or type(size) is not int or not 1 <= size <= 250000:
        raise ValueError("unsafe input identity or size")
    path = root / "inputs" / (checksum + ".blob")
    if path.parent.resolve() != path.parent:
        raise ValueError("unsafe input location")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("regular staged blob required")
        payload = stream.read(size + 1)
    if len(payload) != size or sha256(payload).hexdigest() != entry["sha256"]:
        raise ValueError("staged input size or checksum mismatch")
    return payload


def catalog_for(root):
    config = read(root / "config.json")
    mode = config["mode"]
    if mode not in ("real", "fixture"):
        raise ValueError("invalid runtime mode")
    catalog_path = root / "snapshot/protocols.json"
    if digest(catalog_path) != config["snapshot_sha256"].get("protocols.json"):
        raise ValueError("catalog frozen snapshot checksum mismatch")
    catalog = read(catalog_path)
    if catalog["schema_version"] != 1:
        raise ValueError("unsupported protocol catalog")
    return mode, catalog["protocols"]


def protect_completed_control(root, entry):
    path = root / "predecessor.json"
    if not path.is_file():
        raise ValueError("prior completed-control history required")
    checksum = read(root / "config.json").get("predecessor_sha256")
    if not valid_hash(checksum) or digest(path) != checksum:
        raise ValueError("predecessor history checksum mismatch")
    history = read(path)
    if type(history.get("jobs")) is not list:
        raise ValueError("prior completed-control history malformed")
    for row in history["jobs"]:
        if (row.get("stream") == "PCR-005" and row.get("action") == "rna"
                and row.get("state") == "verified" and row.get("input_sha256") == entry["sha256"]):
            if not valid_hash(row.get("output_hash")):
                raise ValueError("prior completed-control custody unverified")
            raise AlreadyCompletedControl("published control is already verified in predecessor history")
    raise ValueError("completed PCR-005 custody missing; real archive replay is not authorized")


def provider_url_matches(url, format_name, source_id, selected):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.fragment:
        return False
    if format_name == "figshare_article":
        article, version = source_id.removeprefix("FIGSHARE:").split(".v")
        return (parts.netloc == "api.figshare.com" and not parts.query
                and parts.path == f"/v2/articles/{article}/versions/{version}")
    params = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True, max_num_fields=8)
    if format_name == "geo_soft":
        return (parts.netloc == "www.ncbi.nlm.nih.gov" and parts.path == "/geo/query/acc.cgi"
                and params == {"acc": [source_id], "targ": ["self"], "form": ["text"], "view": ["brief"]})
    source, accession = source_id.split(":")
    direct = f"EXT_ID:{accession} AND SRC:MED" if source == "MED" else f"PMCID:{accession}"
    allowed_queries = {direct.lower()}
    doi = selected["identifiers"]["doi"]
    if doi is not None:
        allowed_queries.add(f"doi:{doi}")
    queries = params.pop("query", [])
    page_size = params.pop("pageSize", ["1"])
    return (parts.netloc == "www.ebi.ac.uk" and parts.path.lower() == "/europepmc/webservices/rest/search"
            and params == {"resultType": ["core"], "format": ["json"]}
            and page_size == ["1"] and len(queries) == 1 and queries[0].lower() in allowed_queries)


def provider_retrieval(root, entry, stream, selected):
    """Match a successful versioned retrieval, independent of mutable source rows."""
    database = root / "programme.sqlite3"
    if not database.is_file() or database.resolve() != database:
        raise ValueError("provider retrieval ledger required in real mode")
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            receipts = db.execute(
                """SELECT url FROM retrievals
                   WHERE status='ok' AND stream=? AND source_id=? AND sha256=? AND bytes=? ORDER BY id""",
                (stream, entry["source_id"], entry["sha256"], entry["size_bytes"]),
            ).fetchall()
    except sqlite3.DatabaseError as error:
        raise ValueError("provider retrieval ledger unavailable") from error
    for (url,) in receipts:
        if type(url) is not str or len(url) > 1000:
            continue
        try:
            if provider_url_matches(url, entry["format"], entry["source_id"], selected):
                return {"url": url, "sha256": entry["sha256"]}
        except ValueError:
            continue
    raise ValueError("matching successful provider retrieval required in real mode")


def qualification_input(root, protocol, entry, stream, mode):
    source_id = source_identity(entry["format"], entry["source_id"])
    if stream not in protocol["streams"] or entry["role"] != "primary":
        raise ValueError("stream or input role unregistered for metadata qualification")
    registered = protocol["input_formats"][entry["format"]]
    if not 1 <= entry["size_bytes"] <= registered["max_bytes"]:
        raise ValueError("metadata input exceeds format bounds")
    if entry["format"] == "europepmc_core":
        source, accession = source_id.split(":")
        query = f"EXT_ID:{accession} AND SRC:MED" if source == "MED" else f"PMCID:{accession}"
        url = registered["source_url_template"].format(query=quote(query, safe=""))
    elif entry["format"] == "figshare_article":
        article, version = source_id.removeprefix("FIGSHARE:").split(".v")
        url = registered["source_url_template"].format(article=article, version=version)
    else:
        url = registered["source_url_template"].format(source_id=source_id)
    selected = semantic_metadata(read_input(root, entry), entry["format"], source_id)
    priorities = dict(protocol["streams"][stream], source_readiness=registered["source_readiness"])
    locked = dict(
        entry, registered_source_url=url,
        evidence_admissibility="public_source_metadata_only" if mode == "real" else "invented_software_control",
        access_and_rights=registered["access_and_rights"],
        metadata_sha256=key_for(selected),
        source_version=selected.get("version") or selected.get("declared_series_last_update") or "exact_payload_digest",
    )
    if mode == "real":
        locked["provider_retrieval"] = provider_retrieval(root, entry, stream, selected)
    return locked, priorities


def archive_input(root, protocol, entry, assignment, mode):
    question = protocol["questions"].get(assignment["question_id"])
    if question is None or assignment["stream"] != question["stream"]:
        raise ValueError("unregistered published control question")
    source, = question["inputs"]
    expected = source["fixture"] if mode == "fixture" else source
    if any(entry[name] != source[name] for name in ("role", "source_id", "format")):
        raise ValueError("unregistered published control input")
    if any(entry[name] != expected[name] for name in ("size_bytes", "sha256")):
        raise ValueError("published control requires the exact pinned input")
    document = protocol["protocol_document"]
    if digest(root / "snapshot" / document["path"]) != document["sha256"]:
        raise ValueError("published control protocol checksum mismatch")
    if mode == "fixture":
        path = root / "snapshot" / expected["path"]
        if path.stat().st_size != entry["size_bytes"] or digest(path) != entry["sha256"]:
            raise ValueError("published control fixture checksum mismatch")
    else:
        protect_completed_control(root, entry)
    priorities = dict(question["priority_inputs"], priority=question["priority"])
    return dict(
        entry, url=source["url"], source_version=source["version"] if mode == "real" else "invented_software_fixture",
        access_and_rights=source["access_and_rights"] if mode == "real" else "repository-owned invented software control",
        evidence_admissibility="reviewed_archived_predictions" if mode == "real" else "invented_software_control",
    ), priorities


def protocol_digest(protocol):
    """Omit scheduling-only policy from the hash of the scientific protocol."""
    eligibility = dict(protocol)
    if "streams" in protocol:
        eligibility["streams"] = sorted(protocol["streams"])
    if "input_formats" in protocol:
        eligibility["input_formats"] = {
            name: {key: value for key, value in details.items() if key != "source_readiness"}
            for name, details in protocol["input_formats"].items()
        }
    if "questions" in protocol:
        eligibility["questions"] = {
            name: {key: value for key, value in details.items()
                   if key not in ("title", "priority", "priority_inputs")}
            for name, details in protocol["questions"].items()
        }
    return key_for(eligibility)


def prepare(root, assignment):
    if not exact_fields(assignment, ASSIGNMENT_FIELDS) or type(assignment["schema_version"]) is not int or assignment["schema_version"] != 1:
        raise ValueError("assignment fields or schema version")
    for field in ("assignment_type", "protocol_version", "stream", "question_id", "question"):
        value = assignment[field]
        if type(value) is not str or not 1 <= len(value) <= 500 or value != value.strip() or not value.isprintable():
            raise ValueError("invalid assignment text")
    mode, catalog = catalog_for(root)
    protocol = catalog.get(assignment["protocol_version"])
    if protocol is None or assignment["assignment_type"] != protocol["assignment_type"]:
        raise ValueError("unregistered protocol or assignment type")
    inputs = assignment["inputs"]
    if type(inputs) is not list or len(inputs) != 1 or not exact_fields(inputs[0], INPUT_FIELDS):
        raise ValueError("exactly one registered input entry required")
    entry = inputs[0]
    if (type(entry["format"]) is not str or type(entry["role"]) is not str
            or type(entry["source_id"]) is not str or not valid_hash(entry["sha256"])
            or type(entry["size_bytes"]) is not int or entry["size_bytes"] < 1):
        raise ValueError("invalid input fields")
    if protocol["action"] == "source_qualification_v1":
        expected_question = f"{assignment['protocol_version']}:{assignment['stream']}:{entry['source_id']}"
        if assignment["question_id"] != expected_question:
            raise ValueError("qualification question ID must match its source and stream")
        locked_input, priority_inputs = qualification_input(root, protocol, entry, assignment["stream"], mode)
    elif protocol["action"] == "rna":
        locked_input, priority_inputs = archive_input(root, protocol, entry, assignment, mode)
    else:
        raise ValueError("unregistered action")
    protocol_hash = protocol_digest(protocol)
    scientific_identity = {
        "mode": mode,
        "assignment_type": assignment["assignment_type"],
        "stream": assignment["stream"],
        "question_id": assignment["question_id"],
        "protocol_version": assignment["protocol_version"],
        "protocol_sha256": protocol_hash,
        "inputs": [{
            "role": entry["role"], "format": entry["format"], "source_id": entry["source_id"],
            "evidence_identity_sha256": locked_input.get("metadata_sha256", entry["sha256"]),
        }],
    }
    candidate = {
        **assignment, "inputs": [locked_input], "mode": mode, "action": protocol["action"],
        "scientific_key": key_for(scientific_identity), "protocol_sha256": protocol_hash,
        "analysis_plan": protocol["analysis_plan"], "priority_inputs": priority_inputs,
    }
    protect_completed_scientific(root, candidate["scientific_key"])
    return candidate


def protect_completed_scientific(root, scientific_key):
    config = read(root / "config.json")
    if config.get("predecessor_sha256"):
        history_path = root / "predecessor.json"
        if digest(history_path) != config["predecessor_sha256"]:
            raise ValueError("predecessor history integrity")
        if any(row.get("scientific_key") == scientific_key and row["state"] == "verified"
               for row in read(history_path)["jobs"]):
            raise AlreadyCompletedControl("scientific method and input already verified in predecessor")


@contextmanager
def admission_lock(root):
    path = root / "admissions"
    try:
        path.mkdir()
    except FileExistsError:
        pass
    else:
        parent_fd = os.open(root, os.O_RDONLY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    if not path.is_dir() or path.resolve() != path:
        raise ValueError("unsafe admission directory")
    with (path / ".lock").open("a") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield path
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def job_spec(manifest):
    return {
        "stream": manifest["stream"],
        "protocol": manifest["protocol_version"] + ":" + manifest["protocol_sha256"],
        "priority": manifest["priority_inputs"]["priority"],
        "action": manifest["action"],
        "scientific_key": manifest["scientific_key"],
        "manifest_sha256": key_for(manifest),
        "input_sha256": manifest["inputs"][0]["sha256"],
    }


def verify_manifest(root, manifest, scientific_key):
    claimed = {field: manifest[field] for field in ASSIGNMENT_FIELDS}
    claimed["inputs"] = [{field: entry[field] for field in INPUT_FIELDS} for entry in manifest["inputs"]]
    reconstructed = prepare(root, claimed)
    seen = dict(manifest)
    locked_at = seen.pop("locked_at")
    if (type(locked_at) is not str or dt.datetime.fromisoformat(locked_at).utcoffset() != dt.timedelta(0)
            or seen != reconstructed or seen["scientific_key"] != scientific_key):
        raise ValueError("locked assignment integrity failure")
    return manifest


def locked_manifest(root, path):
    if not valid_hash(path.stem) or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("invalid assignment lock path")
    return verify_manifest(root, read(path), path.stem)


def enqueue(root, manifest):
    protect_completed_scientific(root, manifest["scientific_key"])
    spec = job_spec(manifest)
    with closing(ledger.connect(root)) as db:
        expected = key_for(spec)
        existed = db.execute("SELECT 1 FROM jobs WHERE key=?", (expected,)).fetchone() is not None
        key = ledger.add(db, spec)
        state = db.execute("SELECT state FROM jobs WHERE key=?", (key,)).fetchone()[0]
    return {"key": key, "scientific_key": manifest["scientific_key"], "state": state, "enqueued": not existed}


def admit_assignment(root, assignment):
    root = Path(root).resolve()
    candidate = prepare(root, assignment)
    scientific_key = candidate["scientific_key"]
    with admission_lock(root) as folder:
        path = folder / (scientific_key + ".json")
        if path.exists():
            manifest = locked_manifest(root, path)
        else:
            manifest = dict(candidate, locked_at=dt.datetime.now(dt.timezone.utc).isoformat())
            atomic(path, manifest)
        return enqueue(root, manifest)


def recover_admissions(root):
    """Finish the lock-to-enqueue boundary without disturbing other locks."""
    root = Path(root).resolve()
    result = {"recovered": [], "blocked_locks": []}
    with admission_lock(root) as folder, closing(ledger.connect(root)) as db:
        queued_locks = {}
        for row in db.execute("SELECT key,spec FROM jobs"):
            spec = json.loads(row["spec"])
            if "scientific_key" in spec:
                queued_locks[spec["scientific_key"]] = (row["key"], spec)
        for path in sorted(folder.glob("*.json")):
            try:
                already_queued = queued_locks.get(path.stem)
                if already_queued is not None:
                    key, spec = already_queued
                    if (not stat.S_ISREG(path.lstat().st_mode)
                            or key_for(read(path)) != spec["manifest_sha256"] or key_for(spec) != key):
                        raise ValueError("queued assignment lock changed")
                    continue
                manifest = locked_manifest(root, path)
            except (ValueError, OSError, KeyError, TypeError):
                result["blocked_locks"].append(path.name)
                continue
            receipt = enqueue(root, manifest)
            if receipt["enqueued"]:
                result["recovered"].append(receipt)
    return result


def load_assignment(root, job):
    root = Path(root).resolve()
    key = job["scientific_key"]
    if not valid_hash(key) or (root / "admissions").resolve() != root / "admissions":
        raise ValueError("invalid assignment location")
    manifest = locked_manifest(root, root / "admissions" / (key + ".json"))
    expected = job_spec(manifest)
    if job != dict(expected, key=key_for(expected)):
        raise ValueError("active job does not match locked assignment")
    return manifest
