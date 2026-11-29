# Phase 2 verification receipt — 29 November 2026

Implemented and reviewed code: `6a45a0516929bac3cd594d8681cbbb8546e216d9`.
Base main: `b9831327c716a243c8f1837219733afd59623c44`; audit PR #3 merged,
with `c34d7fdf1b6be26cf4923bf7ebb81688e1db10c6` an ancestor. This receipt is
added in a later documentation/evidence commit; the installed code remains the
reviewed revision and its complete snapshot hashes are retained.

## What ran

- **39 pytest tests passed in 35.48 seconds** in unchanged Phase 1 Python
  3.13.15 / pytest 9.2.0 / Snakemake 9.27.2. Test health observations are mocked;
  the separate end-to-end batch below uses actual host probes.
- Actual-host **synthetic fixture** batch: 2.194 seconds elapsed,
  0.603 child CPU-seconds, peak sampled process-tree RSS
  121,667,584 bytes (121.7 decimal MB). One PDAC computation,
  Snakemake capacity `--cores 2 --scheduler greedy`, all numerical threads 1.
- Runtime logical bytes increased from 146,997 to
  165,585 during that batch. Minimum sampled free storage
  43,680,301,056 bytes (43.680 GB). These are scoped samples,
  not whole-host causal accounting or hard memory quotas.
- RNA invented control: 10 rows / 5 pairs / 4 structures / 2 cells; 3 versus 2
  successes, +20 percentage points, equal-structure sensitivity 0 points.
  Independent SQL reader matched counts, table and both weighted effects.
- No-op dispatch returned idle with unchanged output hash, mtime and attempt.
  Tests additionally demonstrate failing controls, cooperative interruption,
  SIGKILL recovery, corrupt checkpoints/outputs, inherited locks, concurrent
  claims, snapshot drift, paused real jobs, safe launchd gates and continued
  eligible work while other streams are blocked.
- No real research input was downloaded. No published 73%/45% rates were
  reproduced in this phase. No new biological, therapeutic or RNA finding is
  claimed. The distinct published evidence and source-only feasibility updates
  are documented in the scientific gate audit.

## Host and service preservation

Both actual pre/post health checks passed at 2026-11-29T13:33:58.069397+00:00 and
2026-11-29T13:34:00.267812+00:00. Home Assistant marker and configured VM remained
healthy; HTML hash unchanged. Latest collector deliveries were
46.843 and 49.047 seconds old.
Memory pressure was level 2 before/after, with available-memory indicator
39% → 38%. No other known
research process was detected. Four household configuration hashes matched
the independent baseline. Device/automation behaviour was not exercised.

A398769 source was inspected; no installed runtime, research LaunchAgent or
active known research process was found at baseline. Its mathematics-specific
runner was not reused. Shared-host coordination limits are explicit in the
runbook; no claim of detecting arbitrary unregistered future processes is made.

## Current operational state and evidence

All five real jobs are registered: PCR-001–004 blocked on their scientific
requirements, PCR-005 queued behind the usage pause. **Both fixture and real
runtimes are paused; real attempts = 0; launchd inactive and no plist exists.**
Additional software/service spend £0; unattended model calls 0. The interactive
implementation used Codex following Luke's explicit instruction to proceed
below the reserve; this does not claim zero interactive model usage.

[Environment/source](evidence/environment-and-source.json),
[pytest](evidence/pytest.log), [tests XML](evidence/pytest.xml),
[batch](evidence/fixture-batch.json), [health](evidence/fixture-health.json),
[aggregate fixture](evidence/fixture-result.json),
[no-op](evidence/fixture-noop.json), [preservation](evidence/preservation.json),
[real queue](evidence/real-queue-status.json),
[independent review](evidence/independent-review.json).

The independent operational review found no remaining must-fix issue at the
reviewed code commit after a stale-pilot activation defect was corrected.
Live launchd activation/removal and a real archived-data pilot are deliberately
unperformed. A reset date alone cannot release the real queue. Luke's explicit
release is required, followed by the independently verified real pilot and
fresh healthy-service checks before activation. See the [runbook](runbook.md)
for exact status, pause, resume, stop and uninstall commands.
