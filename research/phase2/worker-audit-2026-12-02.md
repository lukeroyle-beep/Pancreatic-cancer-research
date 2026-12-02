# Worker audit and isolated correction, 2 December 2026

The installed worker is **still durably paused**. At 08:25 UK time, its ledger
had 102 verified metadata qualifications, 102 attempts and one queued PCR-002
qualification with zero attempts. No biological analysis ran. The installed
revision remains `a1bc9e75c700ae739d15b514d2781159582767c9`; all 34 frozen file
checksums match. All 102 verified output hashes match their ledger. The original
LockedDesign result remains verified at **one attempt**, with output SHA-256
`54688aa8f4543acb5e395aa03502d58b6640cd38af1d69ab83cb3b2f9727a57e`.
The predecessor's independent `operator_pause` remains intact.

[Read-only receipt](evidence/milestone-20261202/worker-readonly-status.json) binds
these claims to copied SQLite DB/WAL bytes, checked stable before and after
capture, transactions opened with `mode=ro` and `query_only`, source and result
hashes, retained health receipts and bounded host probes. The installed `status`
implementation opens schema-maintaining connections, so this audit used
read-only queries on disposable copies instead. It made no production database,
configuration, pause, scheduler or source changes.

## Persistent postflight failure

Cycle 151 on 1 December retained a successful metadata output but ended
`operationally_deferred` with `postflight_health`. The job preflight at
05:25:23.929634 UTC passed. The postflight at 05:25:29.182720 UTC recorded
`health_measurement_unavailable`, although memory, disk and runtime measurements
had completed. No service fields were returned. Inspection of the exact frozen
`health.py` therefore localises the exception to `services()`: Home Assistant
HTTP, VirtualBox running-VM retrieval, or collector reading/parsing. It does
**not** identify which subcheck failed. The installed handler discards the
exception and component; the schedule error log is empty.

The [retained collector log window](evidence/milestone-20261202/collector-historical-window.json)
has completed, delivered 1/1 batches at
05:24:37.835174, 05:25:41.104216 and 05:26:43.897380 UTC. These observations do
not prove that every collector read, HTTP or VM command succeeded at the exact
postflight instant. No unsupported root cause is assigned.

At 08:25:01 UTC on 2 December, a bounded read-only probe using the installed
code passed: Home Assistant HTTP, the named VM, collector delivery/freshness,
memory and disk limits, and no detected other-research process. This is a spot
check, not release evidence for the durable pause. An initial sandboxed probe
could not read the macOS memory-pressure sysctl; rerunning the same read-only
audit with host access resolved that tooling restriction. It is not a second
production incident.

The repository patch preserves every health threshold and failure reason. It
adds only a component label and exception class to a measurement-failure
receipt, with no command arguments, stderr, credentials or source payload. Fault
fixtures cover HTTP failure, VM failure, missing collector log and a completed
but undelivered collector batch. Future recurrence can identify a subcheck;
these diagnostics cannot reconstruct the missing historical exception.

## Independently reproduced cleanup defect

The old `terminate()` tested the leader's `poll()` and waited only for that
leader. A descendant could survive either when the leader had already exited,
or when the leader exited on SIGTERM while the descendant ignored SIGTERM.
Both cases were reproduced with isolated sleeping processes. Both old-code
regression tests failed with a surviving descendant; each test finalizer killed
and checked its own fixture group. No scientific executable or installed
scheduler was used.

The correction signals the owned process group even after its leader exits,
waits for group disappearance, escalates to SIGKILL after five seconds, and
checks disappearance for another bounded five seconds. A missing group is an
ordinary successful cleanup; permission or timeout failures remain errors. A
cleanup error now leaves a retained attempt and durable
`process_group_cleanup_failed` pause instead of bypassing final accounting.
This governs descendants that remain in the session-created group. It makes no
new claim about a deliberately detached process that creates its own session.

The isolated cleanup fixtures passed after the change. The targeted runner and
diagnostics tests passed **28/28** in 47.79 seconds with the existing Python
3.13.15/Snakemake environment. The complete phase2 suite passed **116 tests and 18 subtests** in 53.31
seconds. The test receipt is recorded in
[worker-test-summary.json](evidence/milestone-20261202/worker-test-summary.json).
All numerical library thread settings were one. The first broader sandboxed
attempt could not create Snakemake's existing Mac cache; its pre-existing
interruption fixture then terminated that test process after a missing
checkpoint. The host-access rerun is the valid integration result. These are
software fixtures, not archived or new scientific results.

## Installation and next action

No corrected runtime was installed or activated. The current label
`uk.lukeroyle.pdac.standing.v1` remains registered to v2 with a 900-second interval,
253 recorded launches, last exit code zero and no active invocation at capture.
Its next timer invocation will observe the retained pause; an exit code zero
for that check is not work completion. Daily discovery was due **2 December
2026 at 00:00 UK**, but remains blocked. There is no promised resumption time.
The queued metadata identity and attempts are unchanged.

The A398769 dispatcher lock exists; exclusive operation and its inherited locks
are preserved. Limits remain one PDAC job, two combined research cores,
single-threaded numerical libraries, 30 GB free space, 250 MB runtime storage,
1 GB sampled RSS and a 300-second job ceiling. No resource setting changed.
The unattended model lane remains `paused_unprotected_subscription_reserve`,
with `initialization_unavailable` in its latest retained telemetry and zero
worker model calls. The code has no production turn transport. Additional spend
remains £0; no claim is made that interactive use can be reserved by this worker.

Source/theorem review and isolated repair validation can continue while paused.
Resumption requires a reviewed, clean, versioned corrected installation and the
[standing runbook](standing-runbook.md) ownership/custody, environment, health,
pilot and release checks, with operator and model pauses retained as applicable.
A healthy spot check alone cannot release v2. The first useful production action
after a valid release is one eligible metadata qualification through the existing
queue with current-revision public discovery. Preparation preserves the existing
queued identity and zero attempts; priority/key selection does not guarantee it
runs first. Never launch a duplicate scientific job manually. Production release and any
new numerical method remain outside this isolated correction.

## Final read-only observation

At **08:39:18 UK time**, the [final capture](evidence/milestone-20261202/worker-final-status.json)
again showed 102 verified metadata jobs, one queued, unchanged attempts and
`postflight_health`. Launch count advanced from 253 to **254**, last exit zero,
with no active invocation and no new programme cycle beyond 151. The timer
continued to respect the pause. The current health spot check passed.
[Before/after preservation](evidence/milestone-20261202/worker-preservation-final.json)
confirms identical production DB/WAL hashes, configuration, installed source,
job rows, attempts, predecessor operator pause and model status.

Review added explicit `uri=True` to copied-ledger SQLite connections. Both
captures used disposable database copies and `PRAGMA query_only`; no production
database was opened through SQLite by the audit script. The initial capture remains retained.
The test summary now distinguishes 116 pytest tests plus 18 subtests from
JUnit's reported count of134 (116 serialized testcase elements plus18 subtests). No new executable worker change or
scientific run was made during this final check.


## Isolated release preparation

Review found that the historical v1 migration resets discovery and is pinned to
a different predecessor; legacy uninstall overwrites the hold reason and rollback
resumes the original consumer. The new
[`prepare_v2_successor.py`](prepare_v2_successor.py) is a bounded, default-read-only
v2 custody path. It retains exact paused settings, both full ledgers, noninitial
search cursors/due times, manifest/input/output/attempt custody, raw submissions
and the original operator-held one-attempt RNA archive. It acquires existing
consumer exclusions, rejects unknown ownership/source changes, atomically refuses
an existing target, and leaves a durable incomplete marker before inherited
release state can enter a partial clone. It never executes or schedules work.

Nineteen disposable preparation fixtures passed, including 102 verified synthetic
metadata identities plus one unattempted queued identity, source/specification
rejection, concurrent consumers, failed bootout, copy/second-backup failures and
no-overwrite retry. The second-backup fixture explicitly verifies the inherited
`released=1` ledger cannot use generic resume after failure. These fixtures do not
use production databases or launchd. A separate reviewed one-use commissioning
guard makes the later hold disposition concrete. The
[release package](worker-release-decision-2026-12-02.md) specifies one owner decision
covering a bounded diagnostic pilot and conditional activation. Isolated repairs
were already authorised; no production mutation or hold release took place.


## Handoff observation

The default live **read-only plan**, at clean code checkpoint
`82e595eb867fc235df46da88c2b1e9e35d7fb82a`, passed without `--prepare`:
v2 is the exactly owned consumer, its health hold/custody match, and the proposed
v3 path is absent. The [plan receipt](evidence/milestone-20261202/worker-readonly-preparation-plan.json)
is readiness evidence only; no successor was created or run.

At **09:21:31 UK on 2 December 2026**, the
[handoff capture](evidence/milestone-20261202/worker-handoff-status.json) and
[preservation comparison](evidence/milestone-20261202/worker-preservation-handoff.json)
confirmed unchanged production DB/WAL/config hashes, all 34 frozen source files,
102 verified metadata outputs, the same queued zero-attempt identity, all 102
standing attempts and the original one-attempt RNA archive. The durable health,
original operator and model pauses remain unchanged. Launch count is **257**
(initially 253), last exit zero, interval 900 seconds and no active invocation;
programme cycle count remains 151. The additional timer invocations observed the
pause. The fresh household/resource probe passed, without releasing that hold.

The final complete isolated suite passed **162 tests plus 18 subtests**; JUnit
reports 180 tests including subtests and serializes 162 testcase elements.
The earlier cleanup suite remains historical 116 tests plus 18 subtests
(134 reported tests, 116 serialized testcase elements). No production execution,
new numerical scientific result, unattended model turn or additional spend
occurred. Next timer observation is conditional on the logged-in awake Mac;
useful dispatch still requires the explicit staged diagnostic disposition.
