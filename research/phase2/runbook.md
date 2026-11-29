# Operate the PDAC Phase 2 workflow

For the new standing successor see [standing-runbook.md](standing-runbook.md).
This runbook retains the known-good finite predecessor and historical receipts.
Do not reinstall or reseed it during successor operation.

**Current state, 29 November 2026:** following merged PR #4 and Luke's explicit
instruction to initiate real research, the existing real runtime was released.
Its first PCR-005 pilot passed and the user LaunchAgent was registered. A second
manual dispatch was idle with unchanged output and attempt count. See the
[real-pilot receipt](real-pilot-2026-11-29.md). After Luke resolved the macOS
Documents-access prompt, a [natural timer run](schedule-verification-2026-11-29.md)
was observed to complete successfully at 15:02 UTC. PCR-001–004 remain
scientifically blocked; no new analysis was performed by that scheduled check.
The [PCR-001 qualification and next assignment](pcr001-next-assignment.md)
record the separate interactive research work. The installation history below records the earlier paused delivery;
do not repeat the initial release or installation on the live runtime.

The original implementation was on `research/pdac-phase2-local-workflow`, based on merged
main `b9831327c716a243c8f1837219733afd59623c44`. PR #3's audited commit is an
ancestor; no unmerged audit dependency exists. The real queue was installed
**paused**, with no launchd registration. The user permitted implementation
below the model-usage reserve on 29 November, not an early real-job launch.
Do not infer either authorization or model balance from a calendar reset.

## Installed commands

The persistent real runtime is outside Git:
`/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime/pdac`.
The independent fixture runtime is its sibling `pdac-fixture`. Both retain frozen
source and separate ledgers, inputs, outputs, checkpoints and health receipts.
They do not share A398769 state or data.

```sh
PDAC_CONTROL='/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime/pdac/control'

# Status: gates, attempts, output hashes, paused/released state and consumed time
"$PDAC_CONTROL" status

# Pause / stop: cooperative, durable; check status for any running job to finish
"$PDAC_CONTROL" pause
"$PDAC_CONTROL" stop
"$PDAC_CONTROL" status

# ONLY after Luke explicitly releases the real-work pause:
"$PDAC_CONTROL" resume --release-pause 'Luke explicitly released real PDAC work; record the authorization date here'

# One bounded pilot batch, including an independent reader and pre/post health
"$PDAC_CONTROL" dispatch
"$PDAC_CONTROL" status

# Later resume after an ordinary resource/operator pause; release stays recorded
"$PDAC_CONTROL" resume

# ONLY after a verified real pilot and healthy household services:
"$PDAC_CONTROL" install-launchd

# Remove only this runtime's user-level service; retain all evidence and code
"$PDAC_CONTROL" uninstall
```

Do not run the release or install commands merely because they are documented.
`resume` without a recorded release cannot release a real queue. A fixture pilot
cannot unlock launchd. No calendar-triggered release exists. When live, the
LaunchAgent label is `uk.lukeroyle.pdac.phase2`, interval 900 seconds, background
priority, no RunAtLoad or KeepAlive loop. It depends on login and cannot run
through shutdown/sleep. An empty/blocked queue idles without new attempts.
Inspect an installed service with:

```sh
launchctl print "gui/$(id -u)/uk.lukeroyle.pdac.phase2"
```

A configured interval or registered service is not proof that it is completing
cycles or analysing data. Check run-count increments and successful exit, then
inspect the ledger's eligible jobs and attempts. With no eligible jobs, this
worker returns without starting Snakemake or refreshing household-health probes.
Do not requeue a completed analysis merely to create activity. The initial
permission stall was before the research monitor, so the 300-second attempt
budget did not terminate it. No timer, code or ledger change was necessary after
the permission issue was resolved.

The uninstall operation checks ownership and verifies unload before removing the
plist. Failure retains the plist and reports an error. Stop is cooperative at
the next monitor check, normally seconds; health commands have bounded timeouts.
The dispatcher alone may terminate its own workflow process group, never another
research job or a household service.

## Installation and immutable provenance

Installation was performed with the recorded committed revision and saved
snapshot hashes. To create a new reviewed runtime at a **new empty path**, run
from the repository root:

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B phase2/control.py \
  --root '/absolute/new/pdac-runtime' init --mode real
```

The environment inventory, interpreter hash, Phase 1 `requirements.lock` hash,
source Git revision, all snapshot hashes and protocol hash are captured. No pip
install, package upgrade, model download or author folding software is required.
The historical RNA integrity checker uses only the standard library and runs in
Phase 1 with its environment recorded. The older pharmacotyping checker requires
openpyxl 3.1.5; it is not run or installed here. If later needed, isolate those
pins in another environment and record it; do not mutate Phase 1.

PCR-001/002/003/004 are blocked ledger jobs, not automatic literature agents.
Each has a next assignment and stop condition in `snapshot/workstreams.json`.
The real PCR-005 job completed on 29 November; its retained result is verified.
The initial registry describes installation-time gates; use `control status`
for the live ledger. Its only acquisition
route is the fixed versioned Zenodo CSV, capped at 1,039,675 bytes and an exact
SHA-256. Partial downloads are removed; corrupted cached input stops. Original
archive terms and provenance are retained locally. No raw CSV enters Git.

## Claims, interruption and resource limits

SQLite keys bind workstream, protocol, input digest, parameters and source
manifest. `BEGIN IMMEDIATE` claims one job. A nonblocking OS flock excludes
overlapping dispatchers; Snakemake inherits it so a killed parent cannot race
an orphaned workflow. `--nolock` disables Snakemake's redundant persistent locks:
the dispatcher owns concurrency for its isolated runtime. A second worker lock,
active ledger claim, snapshot check and pause check also protect direct child
invocations. Do not invoke Snakemake manually against a live runtime.

Outputs/checkpoints use fsync and atomic rename. Interrupted arithmetic fixtures
resume from independently checked complete prefixes. The small RNA batch is an
atomic checkpoint: interrupted parsing/bootstrap restarts from the verified
cached input; no partial inference is accepted. Maximum two attempts, including
interruption; failed scientific controls block immediately. Only transient public
acquisition errors retry. Recover only after the OS lock is free. Retained
verified outputs are hash-checked before a no-op; corruption blocks instead of
silently accepting or recomputing. Keep a failed runtime for diagnosis.

| Constraint | Implementation |
|---|---|
| One PDAC compute job | One claim, one Snakemake producer, threads=1 |
| Combined pilot ceiling two research cores | PDAC single thread; accepted A398769 runner single worker. Refuse detected other research; hold its dispatcher lock when installed. Unknown coordination defers. No changes to mathematics code/schedules. |
| Numerical libraries | OMP/OpenBLAS/MKL/vecLib/NumExpr/BLIS fixed to 1 |
| Memory | Defer at pressure 4, available-memory indicator below 35%, or unknown probe; stop PDAC process RSS at sampled 1 GB |
| Storage | Require 30 GB free, total PDAC runtime under 250 MB; each attempt log capped at sampled 2 MB; fixed download size |
| Duration | 300 seconds per attempt; at most two attempts per approved finite job |
| Health | Home Assistant port 80 marker + known VM, collector latest completed delivery <=180 seconds; pre/post and every 30 seconds during work; resource check each second |
| Spend/inference | No model clients, inference process, payment API or paid dependency; unattended additional spend £0 |

These are conservative polling limits, not OS resource quotas; brief peaks can
occur between checks. Process inspection cannot prove that an arbitrary future
unregistered research process will not start. A398769's observed single-worker
contract plus PDAC's one task establishes the intended two-core pilot ceiling;
any new multiworker programme needs reviewed shared coordination first. Both
programmes must not be independently expanded. An unrelated home-service failure
still pauses PDAC without attributing causation.

## Reporting and rollback

`jobs.sqlite3`, `results/`, `health/`, `checkpoints/`, `logs/`, `config.json` and
`reasoning-handoff.json` are durable local evidence. Worker errors emit classes
and aggregate context, never raw input rows. A blocked job releases its slot;
independent eligible jobs continue on the next dispatch. A scientific decision
handoff records question, evidence, alternatives and decision needed; background
execution never answers it with a model or changes the mandate.

To reproduce fixtures independently, use `init --mode fixture` at a fresh path,
then its `control resume`, `control dispatch`, and `control dispatch` again. The
second call must be idle with identical result hash/mtime and attempt count.
The fixture tests also cover deliberate failure, cooperative interruption,
SIGKILL of dispatcher/workflow, bounded recovery and overlapping invocations.

Rollback: stop, uninstall the specific service if registered, retain runtime
evidence, and revert the research branch/PR changes if desired. Do not remove or
change Phase 1, A398769, Home Assistant, collector, system services or credentials.
Merging, original discovery, held-out response analysis and publication remain
Luke's decisions. Consult the verification receipt for what actually ran.
