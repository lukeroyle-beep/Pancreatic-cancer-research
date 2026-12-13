# Mathematics priority and the PDAC hold

Engineering handoff, 13 December 2026. **Hold local execution.** The only new
operation is a one-shot historical evidence check on an independent Linux host.
It cannot start pancreatic ductal adenocarcinoma (PDAC) research. No compute,
accounts, recurring work or transport have been provisioned.

## Decision

Mathematics can wake every 900 seconds and has reviews at 08:00 and 20:00
UK time (Greenwich Mean Time in December). A late wake, restart or sleep can
erase an offset. Even a whole-cycle exclusive lock can be won by PDAC first.
A missing or replaced lock can separate the contenders. A reporter or descendant
can outlive the lock and still match the Mathematics process check. Blocking
only the inner job also leaves discovery and review outside the boundary.
Without changing Mathematics, we cannot guarantee it first access locally.

Keep all PDAC activity off the Mac, including probes, discovery, status,
reporting and rollback. Even a process that immediately refuses can be visible
to Mathematics. The branch guards are defence in depth for the documented
entry points. They cannot disable installed copies, arbitrary direct imports
or an existing service. Do not run any command below on the Mac.

The [12 December observations](../research/phase2/restart-20261212/runtime-inspection.json)
record a disabled, unregistered worker, operator_pause, 146 verified metadata
entries, one queued and none running. The evening review was reported disabled
but its identity was not independently established. The installed version 8
worker at 409bb8454a6496fe51adece1c8cf50fd1a985fbd predates merged change 18.
The installed reporting path pins the old runtime. Five reporting files differed
from the recorded reporting revision. The [verification receipt](../research/phase2/restart-20261212/verification.json)
belongs to f79122279e825354b6d94e3f270478d6683ac370. Neither receipt describes
the current installation or validates this new code.

## Launch and rollback of the check

Use an independently verified, separate Linux machine with trusted Python,
no Mac mounts or shared runtime, no production credentials, callbacks or job
runner, and no network access during the check. A Linux guest on the Mac is
unsuitable. Platform checks alone cannot verify separation. If uncertain, stop.
Use only offhost/check.py and the two named public receipts from the reviewed
tree in their repository layout. From the staged root run in Bash

```bash
set -eo pipefail
d=research/phase2/restart-20261212
cat "$d/verification.json" "$d/runtime-inspection.json" | python3 -I -S -B offhost/check.py check
rc=0
python3 -I -S -B offhost/check.py check </dev/null || rc=$?
test "$rc" = 2
```

Expect exit 0 and historical_receipts_checked for the original byte sequence,
with live_status unknown and both permissions false. Missing, altered, reversed
or extra bytes fail closed, as does the empty-input control (exit 2). Replaying
identical evidence cannot establish freshness. Ignore partial output on errors.

Rollback is to interrupt the check, close its input and discard the isolated
staging area. No state is committed. Do not restore a launcher, register an
agent, roll back to an older executable, delete a lock or clear a pause.

## Reproduce the engineering tests

Use an isolated engineering checkout, Python 3.12 on Linux and an existing
read-only Mathematics checkout named by MATHS_REPO. Only the two pinned
source files are needed from Mathematics. From this repository root run

```bash
set -e
refs=$(mktemp -d)
math=cad333f1a5d3b6b8857d2e50f3fb7161ff721328
for f in runner.py exclusive.py; do
  git -C "$MATHS_REPO" show "$math:research/a398769/programme/$f" > "$refs/$f"
done
MATHS_SOURCE="$refs" PYTHONPATH=phase2:phase2/tests:reporting:offhost python3 -B -m unittest \
  test_boundary test_standing test_restart_compatibility test_launch_reporting \
  test_site_reporting test_upload test_export_worker_status
```

Require 113 passing tests with no skips. Without MATHS_SOURCE two comparisons
skip. The harness checks source digests and exercises selected Mathematics
lock and process guards against temporary paths and controlled processes.
Nine virtual wakes include both review times, a late and repeated wake and
a sleep gap. Each of three start orders matched the no-worker baseline
(27 first attempts admitted, zero retries), as did nine post-rollback wakes.
Negative controls exposed contention, a detached reporter and a surviving
child. The operator fixtures check refusals, path replacement, interruption,
repeated rollback and preservation of queue, history, pause and disabled
service markers. This measures admission only. It does not measure elapsed
delay, simulate the entire scheduler or establish live service state.
The full pytest and Snakemake suites were not rerun.

## Release decision

Hold pending independent review and full regression testing. Keep both local
services paused through the 24 December checkpoint and beyond unless explicitly
released. No date or successful check grants permission. Before a separately
authorised canary, verify physical separation and absence of shared resources,
identify both disabled services and any surviving processes, and establish
a read-only baseline of queues, history, pauses, registration and Mathematics
dispatch times. Hold on missing evidence or survivors. Compare the same state
and scheduled versus actual starts through overlap, restart and rollback.
Any attributable delay, deferral or unexpected change fails the canary.
An off-host research runner, scientific approvals and migration of reporting
would require separate review. This change supplies none of them.
