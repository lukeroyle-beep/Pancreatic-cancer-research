# Natural schedule verification — 29 November 2026

**The 900-second worker is recurring successfully after Luke resolved its
macOS Documents-access permission. It is not currently performing new research
analysis: there are no eligible queued jobs.** No runtime, plist, interval,
environment, scientific gate or ledger entry was changed during verification.

The previous observation found process 22603 stalled opening its Python script,
with matching macOS privacy requests for Documents access. Luke then reported
fixing the permission. At 14:51 UTC, launchd showed that invocation had exited
with code 0. Its registration remained intact, so no reload or forced restart
was justified. The earlier pilot receipt had verified registration and a manual
dispatch only; this receipt adds natural timer evidence.

## Actual timer evidence

The [read-only observer](evidence/schedule-20261129/observe_schedule.py) began at
14:54:01 UTC with run count 1, `not running`, exit code 0, and a 900-second
interval. It polled launchd every two seconds, retaining changed states and
minute samples, without invoking `dispatch`, `kickstart`, bootstrap or a new
job. At **15:02:05.468 UTC** it observed **run count 2**, `not running`, and
**exit code 0**. This is the observation time, not a claim of an exact start time.
The [timer receipt](evidence/schedule-20261129/natural-timer.json) retains the
before/after ledger, output hashes and timestamps, configuration hash and samples.
PDAC-only [launchd log messages](evidence/schedule-20261129/launchd-recurrence.json)
also record service inactivity at 14:47:04.607 and 15:02:05.072 UTC, **900.465
seconds apart**. These are completion observations, not exact start timestamps.

The [separate invariant check](evidence/schedule-20261129/invariant-check.json)
requires the successful new invocation, unchanged plist, unchanged ledger and
result hash/mtime, matching observer code hash and zero new research attempts.
The observer's generic `status` field alone is not the full acceptance test.
Its [interpreter identity and command](evidence/schedule-20261129/observation-environment.json)
are separate from the unchanged research execution environment.

The original 900-second property list still has SHA-256
`19cd62c682e8a29c4627509ae16fa92dc92cb27ff55effc43942ba7059aa518f`.
`StartInterval` is an interval schedule, not a promise of wall-clock quarter-hour
starts or a mechanism to wake a sleeping Mac. The installed macOS manual states
that firings during sleep or an already-running invocation are missed. The
[platform-reference receipt](evidence/schedule-20261129/platform-reference.json)
pins the local manuals; see also Apple's
[timed-job documentation](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html).
One fresh completed cycle is demonstrated; indefinite future uptime is not.

## What work the scheduled invocation performed

No new analysis attempt was recorded. PCR-005 remains verified at attempt 1,
with output SHA-256
`54688aa8f4543acb5e395aa03502d58b6640cd38af1d69ab83cb3b2f9727a57e`.
PCR-001–004 remain blocked with zero attempts. The queue has zero eligible
jobs. Thus the scheduled invocation did not launch another research analysis,
recalculate the published result, or advance a blocked stream.

The frozen dispatch code checks completed-output integrity and returns when
there are no eligible jobs, before the health/compute path. Its exact stdout
return (`idle` versus an early `busy`) was not captured. A one-invocation
`launchctl debug --stdout/--stderr` diagnostic was attempted without triggering
the service, but macOS rejected it with “requires root privileges”. The
[failure receipt](evidence/schedule-20261129/one-shot-capture.json) is retained;
no root retry or configuration workaround occurred. The conclusion is supported
by the run counter, exit code and ledger, not a fabricated stdout receipt.

The original real PCR-005 computation remains established by the
[pilot receipt](real-pilot-2026-11-29.md). New interactive research in this session
is the [PCR-001 source/data qualification](pcr001-next-assignment.md), which
preserves the missing-input and methods gates. It is not represented as work
performed by the background Python worker.

## Preservation, validation and rollback

A [separate current health probe](evidence/schedule-20261129/current-health.json)
and [after-timer probe](evidence/schedule-20261129/post-health.json)
passed Home Assistant, VM, collector freshness and resource checks. All four
household configuration hashes, the runtime configuration, source manifest,
interpreter and dependency inventory matched the pilot. An idle scheduled
invocation does not itself refresh those health checks.

No production code or protocol changed, so the existing fixture suite was not
rerun. Validation used the actual timer, explicit ledger/output invariants,
source/environment verification, current health checks, primary-source
qualification, independent review, JSON/link checks and `git diff --check`.
The stale runbook statement that PCR-005 was still queued was corrected.

There is no scheduler mutation to roll back. Pause/uninstall remain the existing
documented controls if Luke wants the service stopped. Preserve all prior
evidence. This branch is submitted as a draft PR; no merge or scientific
publication is requested.
