"""One bounded child; exception messages/data are deliberately not exported."""
import argparse
import json
import os
from pathlib import Path
import sys

from pdac.common import THREADS, atomic, key_for, read
from pdac.jobs import Retryable, perform
from pdac import ledger, restart_safety
from pdac.runner import exclusive, verify_snapshot

for name, value in THREADS.items():
    os.environ[name] = value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--key", required=True)
    args = parser.parse_args()
    # A direct child invocation must not write failure.json into a held runtime.
    if restart_safety.admission_hold(args.root):
        return 2
    claimed = False
    try:
        root = args.root.resolve()
        if Path(__file__).resolve() != root / "snapshot/worker.py":
            raise ValueError("worker must execute frozen source")
        config = verify_snapshot(root)
        if restart_safety.config_hold(config):
            return 2
        with exclusive(root / "worker.lock") as fd:
            if fd is None:
                return 2
            db = ledger.connect(root)
            row = db.execute("SELECT spec,state FROM jobs WHERE key=?", (args.key,)).fetchone()
            allowed = ledger.setting(db, "paused") == "0" and (config["mode"] == "fixture" or ledger.setting(db, "released") == "1")
            db.close()
            if not allowed or row is None or row["state"] != "running":
                raise ValueError("worker requires released active claim")
            spec = json.loads(row["spec"])
            job = read(root / "active.json")
            if key_for(spec) != args.key or job != dict(spec, key=args.key):
                raise ValueError("active specification mismatch")
            from pdac.jobs import check_parent
            check_parent(root)
            claimed = True
            result = perform(root, job, config["mode"])
            atomic(root / "results" / (args.key + ".json"), result)
            return 0
    except Retryable:
        if not claimed:
            return 2
        atomic(root / "failure.json", {"class": "transient_acquisition", "retryable": True})
        return 3
    except Exception as error:
        if not claimed:
            return 2
        atomic(root / "failure.json", {"class": type(error).__name__, "retryable": False})
        return 2


if __name__ == "__main__":
    sys.exit(main())
