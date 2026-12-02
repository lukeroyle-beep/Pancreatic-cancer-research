# Read-only private programme reporting

These tools prepare a strict allowlisted export for the owner's private reporting
Site. They do not execute research, import worker code, open production SQLite
databases, probe household services, release pauses, change schedules or unmask
outcomes. The private Site source and real operational exports live separately
in the private Sites repository; they are not published in this public repository.

Scientific baseline: main `17227360f5004094ee63f7834b2f2e04346cea7d`, observed
2 December 2026 (merged PRs #8 and #9). The later commissioning evidence in
[PR #10](https://github.com/lukeroyle-beep/Pancreatic-cancer-research/pull/10)
was an **unmerged proposal** at this reporting change's final check. Main's
scientific record and newer operational observations are deliberately dated
separately. Import, archived synthetic reproduction and metadata qualification
are different accomplishments. These tools never compute scientific gate scores.

## Repeatable export and upload

Use the actual approved runtime directory as `PDAC_REPORT_RUNTIME`. Supply the
reviewed scientific source revision separately:

```sh
python3 -B reporting/export_worker_status.py \
  --runtime "$PDAC_REPORT_RUNTIME" \
  --source-revision 17227360f5004094ee63f7834b2f2e04346cea7d \
  --output /private/tmp/pdac-worker.json
```

The exporter verifies source/result checksums and stable DB/WAL bytes before,
during and after capture. SQLite is opened only on disposable copies in read-only
transactions. A moving, corrupt or unsupported source fails closed and leaves the
previous output byte-for-byte intact. `--receipt` supports the reviewed retained
receipt schema. V2/v3 layouts are supported; new layouts require review.

Upload the JSON with the signed-in private Site's file picker. The optional
`upload_worker_status.py` sends it to the fixed private Site endpoint and verifies
readback. It expects an already supported service credential in
`PDAC_SITE_SERVICE_TOKEN`, never obtains or persists credentials and refuses
redirects. Credentials must never be placed in source, command arguments or logs.

```sh
python3 -B reporting/upload_worker_status.py /private/tmp/pdac-worker.json
```

Routine export/upload needs neither a reasoning model nor a pull request per job.
No unattended exporter or credential is installed by these tools. The Site polls
its hosted snapshot store every 60 seconds while open; this does not observe the
Mac. With no source export interval, the display remains a dated snapshot and
current activity is unknown. A newer permitted snapshot updates hosted data
without a rebuild. A failed refresh retains the last verified observation and
scientific score; retries never add another logical result. A timer wake-up is
not a promised execution time.

## Privacy and verification

Only explicit fixed explanatory text, public strand identities, enum states,
timestamps, counts and checksum identities leave the exporter. No patient-level
data, raw logs, host paths, credentials, source payloads or masked responses are
exported. Logical job identities survive migration; the reported worker is the
current ledger owner, not necessarily the historical executor. Timer absence is
scoped to the exact queried service/domain. A stopped ledger is not a claim about
arbitrary detached processes or other users' schedulers.

```sh
python3 -B -m unittest discover -s reporting -p 'test_*.py' -v
```

The 14 deterministic tests cover privacy omissions, exact/conflicting duplicates,
retries, stable custody, checksum failures, paused/interrupted commissioning,
GMT/BST, newer snapshots and failed/stale-refresh preservation. Fixtures are
synthetic and temporary; no scientific model is run. No random seed is used.
Validation environment: Python 3.14.4 on macOS; verify the actual interpreter
version for each future run. The private Site also has 22 Node tests for its
schema, consecutive gate arithmetic, API persistence, concurrency and failures.

Rollback removes only this reporting layer or restores the prior Site version.
It never uses worker rollback/resume/install commands. Scientific publication,
new methods, controlled access and external contact retain their existing gates.
