"""SQLite claims are transactional; dispatcher flock owns recovery, not lease time."""
import sqlite3
import time

from .common import canonical, key_for


def connect(root):
    db = sqlite3.connect(root / "jobs.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS jobs (
        key TEXT PRIMARY KEY, stream TEXT NOT NULL, protocol TEXT NOT NULL,
        spec TEXT NOT NULL, priority INTEGER NOT NULL, state TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 2,
        reason TEXT, output_hash TEXT, updated REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS attempts (
        id INTEGER PRIMARY KEY, job_key TEXT NOT NULL, started REAL NOT NULL,
        ended REAL, outcome TEXT, elapsed REAL);
      CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    return db


def add(db, spec, state="queued", reason=None):
    key = key_for(spec)
    with db:
        db.execute("INSERT OR IGNORE INTO jobs(key,stream,protocol,spec,priority,state,reason,updated) VALUES(?,?,?,?,?,?,?,?)",
                   (key, spec["stream"], spec["protocol"], canonical(spec).decode(),
                    spec["priority"], state, reason, time.time()))
    return key


def setting(db, name, value=None):
    if value is not None:
        with db:
            db.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (name, str(value)))
    row = db.execute("SELECT value FROM settings WHERE key=?", (name,)).fetchone()
    return row[0] if row else None


def claim(db, expected_key=None):
    db.execute("BEGIN IMMEDIATE")
    try:
        if setting(db, "paused") != "0":
            db.commit()
            return None
        row = db.execute("SELECT * FROM jobs WHERE state='queued' AND attempts<max_attempts ORDER BY priority,key LIMIT 1").fetchone()
        if row is None:
            db.commit()
            return None
        if expected_key is not None and row["key"] != expected_key:
            raise ValueError("prospectively selected job changed before claim")
        db.execute("UPDATE jobs SET state='running', attempts=attempts+1, updated=? WHERE key=?", (time.time(), row["key"]))
        db.execute("INSERT INTO attempts(job_key,started) VALUES(?,?)", (row["key"], time.time()))
        db.commit()
        return dict(row)
    except BaseException:
        db.rollback()
        raise


def finish(db, key, state, reason=None, output_hash=None):
    now = time.time()
    with db:
        db.execute("UPDATE jobs SET state=?,reason=?,output_hash=?,updated=? WHERE key=?",
                   (state, reason, output_hash, now, key))
        db.execute("UPDATE attempts SET ended=?, outcome=?, elapsed=?-started WHERE job_key=? AND ended IS NULL",
                   (now, state, now, key))


def recover(db):
    # Must only be called under the OS dispatcher lock, inherited by children.
    with db:
        db.execute("UPDATE attempts SET ended=?,outcome='interrupted',elapsed=300 WHERE ended IS NULL", (time.time(),))
        db.execute("UPDATE jobs SET state=CASE WHEN attempts<max_attempts THEN 'queued' ELSE 'blocked' END, reason='interrupted',updated=? WHERE state='running'", (time.time(),))
