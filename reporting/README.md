# Read-only private programme reporting

> **13 December 2026 hold.** Keep the Mac worker and evening review paused.
> Treat local launch, reporting and rollback instructions below as historical.
> Follow the [off-host engineering handoff](../offhost/README.md).

The exporter, uploader and deterministic controller report allowlisted status to
the existing owner-private Site. They do not run research or model turns, probe
household services, release holds or read raw measurements. Real snapshots and
Site source remain in private storage; this public repository contains reusable
code and synthetic tests only.

## Baselines and evidence

The Site's scientific summaries retain the reviewed 2 December baseline
`17227360f5004094ee63f7834b2f2e04346cea7d`. Operational reporting was rechecked on
4 December against main `bcb8afca7e3ef583d25b400ccc9b05b2136fd587` (PRs #10–16
merged). Old failed commissioning is superseded by the
[v8 acceptance](../research/phase2/evidence/review-recovery-20261202/v8-runtime-acceptance.md).
The reviewed installed v8 source is `409bb8454a6496fe51adece1c8cf50fd1a985fbd`.
PCR-006 remains dormant and is not an eligible reporting/dispatch strand.

The exporter independently reconciles an accepted review's packet, public
metadata candidate, structured proposal, admission, scientific/job identities,
input/result checksums and completed cycle. It does not rerun the model or claim
proof of prose entailment. Two metadata readers using the same pinned bytes are
not independent biological validation. Original synthetic reproduction custody
is marked historical; the original worker is not freshly inspected by v8 export.

## Read-only collection and fixed-destination upload

```sh
python3 -B reporting/export_worker_status.py \
  --runtime "$PDAC_REPORT_RUNTIME" \
  --source-revision bcb8afca7e3ef583d25b400ccc9b05b2136fd587 \
  --output /private/tmp/pdac-worker.json
python3 -B reporting/upload_worker_status.py /private/tmp/pdac-worker.json
```

`PDAC_REPORT_RUNTIME` must be the actual approved runtime. The exporter supports
reviewed v2/v3 historical layouts and exactly pinned v8 source/configuration.
It reads stable DB/WAL byte copies, opens only disposable SQLite copies, verifies
frozen source/result/lineage hashes and reads the exact timer registration. It
never imports frozen worker code or calls worker status/control helpers. Unknown
layout, new enum, moving custody or verification failure fails closed.

The uploader uses one fixed HTTPS endpoint, refuses redirects and validates the
entire object before accessing credentials. It authenticates a read before write,
rejects old/conflicting/re-timestamped duplicates and verifies the complete
canonical object after write. No blind network retry occurs within an invocation.

Credentials use the supported existing Site service bearer, stored in one exact
macOS Keychain generic-password service/account. Use the same approved Python
executable as the scheduled worker. Provision explicitly through noninteractive
stdin (`site_credentials.py provision --stdin`) from a secure in-memory source;
never use secret shell arguments, files, logs or scheduled prompts. Provisioning
is add-only and verifies readback. Routine access never enumerates items, unlocks
the Keychain, prompts, changes access permissions or silently rotates a token.
Locked, missing, revoked or expired access retains the last good snapshot. The
Site service does not provide an unattended renewal contract here; replacing an
existing item requires a separately managed secure operator action. An explicit
`--allow-environment-token` supports one-shot in-memory environment compatibility.

## Existing-timer reporting hook

`launch_reporting.py install` is the only component that changes launcher wiring.
It installs a separate private reporting bundle outside Documents and the frozen
runtime, retaining the exact original LaunchAgent plist. Under existing lifecycle
and cycle locks it requires quiescence, verifies source/configuration/interpreter
and changes only `ProgramArguments` for the same existing label. It preserves the
900-second interval, `RunAtLoad=false`, Background/Nice/thread limits, environment
and log paths. It never kickstarts or manually dispatches research.

The launcher starts a bounded detached waiter, then **execs the exact original
command**, preserving PID, launchd parent and natural-cycle identity. Pipe EOF
signals that the original invocation has ended. Reporting gets at most 120 seconds
after a 1200-second completion wait; reporting failure never releases a gate or
retries research. No second scheduler, daemon or reporting model call is added.

```sh
python3 -B reporting/launch_reporting.py install \
  --root "$PDAC_REPORT_RUNTIME" \
  --installation-dir "$PDAC_REPORT_INSTALL" \
  --state-dir "$PDAC_REPORT_STATE" \
  --source-revision bcb8afca7e3ef583d25b400ccc9b05b2136fd587
```

Use new private installation/state directories. The manifest binds all five
reporting files, original command, configuration, interpreter and original plist.
The exporter admits a scheduled feed only if the live wrapped arguments and
manifest/code hashes match. Direct worker registration alone remains a dated
snapshot. `run_site_reporting.py --trigger controlled-reporting-only` can verify
a pending Site update without running the research command.

The controller holds its own nonblocking reporting lock. An outbox retains the
first observation's timestamp across network retries. Only complete authenticated
readback promotes it to `last-good.json`. Logical evidence fingerprints exclude
capture time and volatile timer counts; duplicate work cannot manufacture a fresh
observation. A genuinely newer health/cycle/review receipt is new operational
evidence even when research is deferred. A failed attempt records only a safe
error code locally; it does not advance the published observation.

The Site polls hosted data every 60 seconds while open. A verified hook's source
interval is 900 seconds; after two source intervals it says current activity is
unknown. Scientific text and milestone scores do not update automatically. A
scheduled wake is never a promised job/review time. Unattended publication must
be evidenced by an actual natural timer invocation plus authenticated readback;
installation or a controlled reporting-only upload does not establish that.

### Lifecycle compatibility and rollback

**Before frozen worker install, uninstall, migration or rollback, restore the
original launcher at quiescence.** Those frozen commands intentionally recognize
only the original direct arguments; the separate hook would appear foreign.
Use the exact retained manifest path/hash from installation:

```sh
python3 -B reporting/launch_reporting.py restore \
  --manifest "$PDAC_REPORT_STATE/manifest.json" \
  --manifest-sha256 "$PDAC_REPORT_MANIFEST_SHA"
```

Restore checks ownership and backup digest, reinstates the original plist bytes
and registration and never dispatches work. No research files, schedules beyond
the existing launcher wiring, scientific approvals or holds are changed.

## Verification and privacy

Only fixed text, public identifiers, enum states, times, counts and hashes are
exported. No patient data, raw logs, host paths, source payloads, model prose,
masked responses or credentials leave the exporter. This layer verifies custody
and operational transitions; scientific publication still requires human review.

```sh
python3 -B -m unittest discover -s reporting -p 'test_*.py' -v
```

Tests use temporary synthetic fixtures, fake launchd/Keychain/network and an
invented executable to test PID/pipe behavior. They cover privacy, broken lineage,
retries/counts, old/conflicting/duplicate exports, stable pending timestamps,
full readback, Keychain scope, timer preservation, reporting timeouts and exact
rollback. No random seed or biological computation is involved. The private Site
separately tests the shared schema, gate arithmetic, storage concurrency,
readback/staleness and responsive UI. Test data is excluded from deployment.
