"""Single-use historical engineering audit. No runtime, path or job arguments.

Run on a separately established Linux host only. Platform checks reject obvious
mistakes, not a Linux guest on the protected machine. See README.md.
"""
from hashlib import sha256
import json
import sys

# Byte pins for the two public engineering receipts on f7912227, in wire order.
PINS = (
    (3678, "3ae4247f6324f4b984fabf72147d3458eeea62c2b31356d7f269e91166e2a0ba"),
    (3835, "5f577039434695fec935c273f6f2b8140b2265836f9d7e33166fc0210a37fb24"),
)


def check(stream):
    # Do not deserialize instructions, paths, filenames or arbitrary job objects.
    records = []
    for size, digest in PINS:
        data = stream.read(size)
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise ValueError("unexpected receipt")
        records.append(json.loads(data))
    if stream.read(1):
        raise ValueError("trailing input")
    verification, inspection = records
    ledger = inspection["ledger_observation"]
    sources = verification["source_sha256"]
    reporting = inspection["reporting_code"]
    common = {name for name in reporting if "reporting/" + name in sources}
    if not (
        verification["base_revision"] == inspection["base_revision"]
        and inspection["pdac_launchagent_disabled"] is True
        and inspection["pdac_launchagent_registered"] is False
        and ledger["paused"] is True and ledger["durable_pause"] == "operator_pause"
        and ledger["running"] == 0 and ledger["queued"] == 1
        and ledger["source_qualification_verified"] == 146
        and inspection["installed_worker_revision"] == "409bb8454a6496fe51adece1c8cf50fd1a985fbd"
        and inspection["pr18_installed"] is False
        and inspection["last_good_matches_receipt"] is True
        and inspection["maths_launchagent_registered"] is True
        and inspection["maths_interval_seconds"] == 900
        and inspection["maths_review_uk_times"] == ["08:00", "20:00"]
        and all(item["unchanged_from_start"] for item in inspection["static_identity_checks"].values())
        and common == {"export_worker_status.py", "launch_reporting.py"}
        and all(reporting[name]["sha256"] == sources["reporting/" + name] for name in common)
    ):
        raise ValueError("inconsistent evidence")
    return {
        "status": "historical_receipts_checked",
        "observed_utc": inspection["observed_utc"],
        "historical_worker": "disabled_unregistered",
        "historical_pause": ledger["durable_pause"],
        "historical_queued": ledger["queued"],
        "historical_verified_metadata": ledger["source_qualification_verified"],
        "matched_reporting_hashes": len(common),
        "report_revision_mismatches": sum(
            not item["matches_recorded_report_revision"] for item in reporting.values()
        ),
        "evening_review": "reported_disabled_unverified",
        "live_status": "unknown",
    }


def main():
    # A success is for this check only. No queue, state files, subprocesses,
    # transport, worker imports, release tokens, callback or rollback hooks.
    result = {"status": "refused"}
    flags = sys.flags
    if (sys.platform == "linux" and flags.isolated and flags.no_site
            and flags.dont_write_bytecode and sys.argv[1:] == ["check"]):
        try:
            result = check(sys.stdin.buffer)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    result.update(mac_admitted=False, research_admitted=False)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "historical_receipts_checked" else 2


if __name__ == "__main__":
    raise SystemExit(main())
