# Mathematics priority and the PDAC hold

**Keep the PDAC worker and 18:00 UK review paused.** No Mac command is
required. The only candidate for use elsewhere is a one-shot offline check
of two historical receipts. It has no job interface, scheduler, model,
credentials, callback, registration, upload or permission to start research.
Nothing here authorises a release, including after the 24 December checkpoint.

## Why keep execution off the Mac

| Option | What happens at an unexpected Maths wake |
| --- | --- |
| Fail-closed local cycle | Even if discovery, review, computation, reporting and all children share one verified lock, a PDAC-first acquisition denies the next nonblocking Maths attempt. Refusing on a missing or replaced path fixes one unsafe case. It cannot change that ordering. |
| No local process | With an independent host, no shared resources and no Mac-side sender, poller or consumer, the check cannot own a local lock or appear in the Maths process scan. There is no local release deadline to meet. The host assumptions require separate verification. |

An offset disappears on sleep, restart or a late wake. The inner lock also
misses discovery and review. Even after unlocking, a detached reporter, a
survivor with the runtime working directory or an immediately refusing
launcher can trigger peer exclusion. A termination request cannot prove
timely cleanup. Leave the existing local directories and locks in place.
The pinned Maths guard requires the legacy v2 root and its three lock files.
Moving or deleting them could itself block dispatch.

The [restart verification](../research/phase2/restart-20261212/verification.json)
and [inspection](../research/phase2/restart-20261212/runtime-inspection.json)
at `f79122279e825354b6d94e3f270478d6683ac370` describe 12 December only.
They recorded a disabled, unregistered worker with `operator_pause`, one
queued, none running and 146 verified metadata entries. The evening review
was reported disabled. Its identity was unverified. The installed v8 worker
(`409bb8454a6496fe51adece1c8cf50fd1a985fbd`) predated merged PR #18 on
`main` (`c647e5c797afe8cfb5d1f6abeb3eb2342bc74853`). The wrapper and
exporter pin the old identity. Five reporting files matched their manifest
hashes but differed from the manifest's stated reporting revision. Two of
those hashes also occur in the verification receipt. Keep last-good and
pending reporting data intact.

## Launch and rollback of the check

Only use a separately verified physical Linux host with trusted Python,
no shared Mac storage, runtime, credentials, network, remote management
hook or scheduled input. A guest on the protected Mac is unsuitable.
If separation or provenance is uncertain, stop. This handoff provisions
nothing. Never stage the worker, reporting code, databases or work queues.

On that host alone, stage exactly these three regular files from the same
reviewed commit in a fresh private directory. Verify their SHA-256 values
against this reviewed list. From the staging root in Bash run

```bash
set -eo pipefail
sha256sum -c - <<'PINS'
55a4bda48a9fe17d8f6ef88b87dfdde7fd06263d4e57dcffbd58670681b3e948  offhost/check.py
3ae4247f6324f4b984fabf72147d3458eeea62c2b31356d7f269e91166e2a0ba  research/phase2/restart-20261212/verification.json
5f577039434695fec935c273f6f2b8140b2265836f9d7e33166fc0210a37fb24  research/phase2/restart-20261212/runtime-inspection.json
PINS
d=research/phase2/restart-20261212
cat "$d/verification.json" "$d/runtime-inspection.json" | python3 -I -S -B offhost/check.py check
rc=0
python3 -I -S -B offhost/check.py check </dev/null || rc=$?
test "$rc" = 2
```

Require exit 0 with `historical_receipts_checked`, `live_status=unknown`
and both permissions false. The empty-input control must refuse with exit 2.
Reject partial output and errors. Replaying identical bytes conveys no
freshness. Linux and interpreter flags catch some operator mistakes. They
cannot attest physical separation.

**Rollback** interrupts any outstanding check, closes its input, confirms
the checker exited and discards only the disposable off-host staging area.
Nothing has been committed elsewhere. Never restore an older launcher,
bootstrap a label, clear a pause, delete a peer lock or start a local fallback.

## Source safeguards and test scope

The operator CLI cannot redirect to a previous snapshot. Even status may
write a ledger. A refused stop or pause says nothing about live state.
Only a directly invoked frozen fixture can use status, submit and review
import. The cycle is held even in fixture mode because discovery could
contact a provider. The isolated worker regressions retain synthetic
claims. Real and unknown dispatch, installation via the CLI, direct rollback,
the reporting launcher, watcher, restore, export, upload and credential
provisioning CLIs stay closed. Historical library helpers and preparation
scripts are outside the three-file package. These safeguards cannot police
arbitrary imports, old binaries or existing services. Do not install this
branch over a live runtime.

The engineering tests use disposable files and processes. The protected
fixture includes queue and attempt history, a separate review ledger,
disabled markers, an active internal review flag and retained reporting
state. Tests check identities, modes, timestamps and bytes, and instrument
the command child before script execution for prohibited side effects.
Disabled and missing registration are exercised separately with a fake
service. Tests below the cycle hold stub discovery, transport and dispatch.

The ordering fixture extracts only `dispatcher_lock`, `peer_guard` and
`peer_processes` from hash-checked sources. It checks nonblocking flock
and inspects only fixture PIDs. Ten primary wakes include both Maths review
times, the PDAC evening time, a 17-second late wake, a restart after exit
and one coalesced wake 1,921 seconds late. An extra simultaneous wake
while Maths holds its own lock must return `already_active` in every arm.
Each order must match the no-worker baseline, including after interruption
and discard. The overlapping check acknowledges its second read and cannot
finish until the fixture releases it. One overlap suspends that process
across the simulated wake. Negative controls include real lock contention,
a matching detached reporter, a surviving child and seven injected seconds
of virtual occupancy without a deferral.

The delay measure is the positive difference in logical admission time
for the same delivered wake. Only explicitly modelled local occupancy
advances this clock. No claim is made about elapsed CPU, I/O, network,
sleep behaviour of macOS, launchd jitter, a full scheduler or live timing.
On Darwin the native checker is required to refuse before input. The
positive Linux branch is simulated in a disposable test process. Production
code has no platform override.

## Reproduce in an isolated engineering checkout

Run only the fixture suite in an isolated development environment. Use
Python 3.13.15 with the existing Phase 1 layout, pytest 9.2.0, psutil 7.2.2
and Snakemake 9.27.2. The requirements lock SHA-256 was
`db0f45fca3b9d020404a36b6fe67f9993eafa2fd740554d27126c17cdc4fa745`.
Inputs are deterministic. No random scheduling seed is used. Set
`MATHS_REPO` to a read-only **source checkout** with the pinned objects.
The two excluded tests load historical cycle records. Keep those files
out of this engineering run.

```bash
set -eu
base=$(mktemp -d)
mkdir "$base/refs" "$base/profile" "$base/cache" "$base/temp"
export TMPDIR="$base/temp" MATHS_SOURCE="$base/refs" SNAKEMAKE_PROFILE="$base/profile"
printf 'runtime-source-cache-path: %s/cache\n' "$base" > "$base/profile/config.yaml"
math=cad333f1a5d3b6b8857d2e50f3fb7161ff721328
for f in runner.py exclusive.py; do
  GIT_NO_LAZY_FETCH=1 git -C "$MATHS_REPO" show "$math:research/a398769/programme/$f" > "$MATHS_SOURCE/$f"
done
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export PYTHONPATH=phase2:phase2/tests:reporting:offhost
P="$HOME/Research/environments/phase1/bin/python"
"$P" -B -m pytest -q -p no:cacheprovider phase2/tests reporting offhost \
  --deselect=phase2/tests/test_commissioning.py::test_bounded_partial_coverage_does_not_discard_a_verified_pilot \
  --deselect=phase2/tests/test_commissioning_coverage.py::test_retained_cycle_152_is_coverage_eligible_without_rewriting_receipt
```

Require no failures or skips. Missing Maths sources invalidate the comparison.
The exact commit and run results belong in the draft review record.

## Separate release decision

Keep deployment on hold. Before any separately authorised canary, verify
physical and resource separation, the exact package and its provenance,
both disabled service identities, no matching surviving processes and a
read-only baseline covering locks, queues, history, pauses, registration,
reporting and scheduled versus actual Maths starts. Repeat through overlap,
restart and rollback. Missing evidence, any attributable deferral or delay,
or any unexpected state change fails acceptance. A research runner, data
transfer, reporting migration, scientific review and deployment each
remain outside this engineering check.
