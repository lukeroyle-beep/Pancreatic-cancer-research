# Standing PDAC successor: operational acceptance, 29 November 2026

The standing process is installed at `runtime/pdac-standing-v2`, frozen to
`a1bc9e75c700ae739d15b514d2781159582767c9`. It is published on the research branch
in draft [PR #7](https://github.com/lukeroyle-beep/Pancreatic-cancer-research/pull/7).
It is unmerged. This is public-source discovery and metadata qualification;
**no new scientific analysis qualifies, and real-analysis acceptance remains
outstanding**. No clinical, therapeutic or experimental result is claimed.

## Actual baseline and implementation

Fresh fetch found main at merged PR #6, `e9e5f10434d5f4747714f365835e2da4f1817251`,
with no newer open PR. Work used the dedicated
`/private/tmp/pdac-standing-discovery` worktree. The installed finite worker,
its actual control executable, frozen snapshot, live ledger, current schedule
and required research documents were inspected. The historical installation
registry was not used as current operational status.

The original PCR-005 job is still verified at one attempt, with result hash
`54688aa8f4543acb5e395aa03502d58b6640cd38af1d69ab83cb3b2f9727a57e`.
The original ledger received no inserted or reseeded jobs. Its pause state and
owned LaunchAgent were changed only during the authorized cutover. Its code,
inputs, result and attempts remain available for rollback.

The successor separates persistent source/search records, prospectively locked
assignment manifests, executable jobs and reserved decisions. It uses the
accepted Python/SQLite/Snakemake environment, fixed action catalog, inherited
process locks, health checks, retries and independent readers. See the
[standing mandate](standing-mandate.md), [runbook](standing-runbook.md), and
[source review](standing-source-review.md).

## Tests, reviews and preserved failure

The final code suite passed **107 tests plus 18 subtests**, with no failures or
skips. Tests cover allow/reject admission, independent disagreement, masked
sentinels, protocol and input binding, timestamp/rewording deduplication,
lock-to-enqueue recovery, concurrent dispatch, restart and orphaned results,
original completed-control replay, migration custody, partial/unchanged search
pages, source limits and wrong returned IDs, exhausted/unreadable model quota,
newer pauses, and scientific blockers while another stream advances.
The submitted numerical control fixture has a nonzero 20-percentage-point effect
and independent reader agreement. It is invented data, not a scientific result.

Independent reviewers bound the executable files by Git blob hashes, including
repaired source identity and schedule-ownership checks. A separate review covers
the query repair, migration and current-revision activation gate.
[First review binding](evidence/standing-20261129/review-binding.json),
[migration review](evidence/standing-20261129/migration-review.json),
[final test summary](evidence/standing-20261129/v2-test-summary.json).

The first real pilot at `runtime/pdac-standing-v1`, revision `3e1e2b4`, retrieved
all nine baseline metadata sources and verified one qualification, but all ten
literature searches failed. Bounded comparisons isolated the faulty
`FIRST_IDATE desc` sort; the same search with `FIRST_IDATE_D desc` succeeded.
The filter remains `FIRST_IDATE`. The initial failure was retained, not
reclassified as source exhaustion. Its frozen runtime remains paused and was
never scheduled. [Diagnosis](evidence/standing-20261129/search-sort-diagnosis.json),
[first pilot receipts](evidence/standing-20261129/pilot-v1/runtime-status.json).

The reviewed migration copied the pilot's durable state into a fresh runtime:
one verified qualification, one queued assignment, one attempt and both original
locks were retained byte-for-byte. It added zero attempts and preserved the
original finite-worker rollback target. It refuses cursors/pages from a
successful old-sort search; this pilot had only initial `*` cursors. Only
search due times were reset to exercise the repair. Activation additionally
requires a successful search and a still-verified worker result from the actual
new revision, so inherited pilot flags cannot certify new code.

## Real discovery and qualifications

The corrected pilot successfully executed ten public Europe PMC searches,
covering fresh 90-day indexing windows and separately retained historical
backfill windows across all five streams. It registered **76 new leads** across
PCR-001–004. Eight windows remain paginated, not exhaustive; the two PCR-005
query windows returned zero hits, which does not reopen the completed benchmark.
Identifiers, query bounds, cursors, exclusions, response hashes and selected
metadata fingerprints are retained locally. New-source counts are workload
observations, not scientific success measures.

An initial selected unresolved lead was Dilly's original-cohort Table 1,
`FIGSHARE:32699721.v1`, DOI `10.1158/2159-8290.32699721.v1`. Its actual metadata
response SHA-256 is
`c2a50c4cb51b7f7717e62f3494546bb02163602ca3b84085b08a1094705d2cbf`.
The locked manifest identifies it separately from pooled Table 2 and retains the
provider's declared licence/file identity. The workbook was not opened; the
provider checksum is a claim about its bytes, not local file verification.

Before scheduling, there were six admissions and five verified metadata
qualifications: the two Shi GEO series, Tiriac's article/S5 metadata and Sanger's
article metadata. Dilly's metadata assignment remained queued at cutover.
One qualification was inherited from the first pilot; four ran on the corrected
revision. The worker used independent line-partition or SQLite JSON readers,
matched the locked digest and independently checked selected field agreement.
The actual `control submit --assignment` interface was also exercised by
rewording and resubmitting the existing Dilly assignment: `enqueued=false`, with
six admissions and five attempts both before and after.

No expression matrix, held-out response file, clinical workbook or supplement
measurement file was downloaded by these cycles. PCR-001's earlier missing-gene
audit was not rerun. The Driehuis methods watch received an HTTP-200 browser
challenge and correctly recorded unavailable evidence; it did not claim a
verified index or retrieve an attachment. Its three known filenames remain
source-review leads, not proof of rights, exact method or replicate coverage.

## Scientific gates that remain

| Stream | Failed criteria and next autonomous evidence search |
|---|---|
| PCR-001 | Complete permitted measurements for the same 38 specimens/all 130 genes, exact scoring transformation/standardization and a development-only reproduction target remain unverified. Continue versioned expression/method metadata search; no 123-gene substitute or imputation. |
| PCR-002 | No adequate donor-disjoint PDAC cohort with both measured CDS1 expression and CDS2 perturbation is qualified. Retain the accepted four-donor result and investigate newly indexed cohorts without treating predicted dependencies as measured. |
| PCR-003 | Original-cohort supplement metadata is available, but inhibitor-specific pairing, H95 coverage/detection limits, evaluability and sufficient precision remain unresolved. Continue assay/original-cohort source metadata; mixed-inhibitor or pooled results do not qualify. |
| PCR-004 | Exact fixed-anchor expected-response/fitting/integration method, matched controls, biological replicate IDs, measurements and reuse terms remain unqualified. Retry the methods index daily and investigate other eligible primary leads in this remit. |
| PCR-005 | Complete: original archived exploratory control at one attempt. No new analysis or sequence design. |

The fixed published-control submission-to-worker path passed with invented
numerical fixtures. Its current reviewed numerical action is the archived RNA
control; the completed real identity is rejected. No unreviewed fixed-anchor or
other numerical analysis type was introduced to manufacture a real replication.
A genuinely new executable method or original/held-out question requires its
reserved review before execution.

## Schedule, model and continuing operation

At 16:16:49 UK time, the predecessor label `uk.lukeroyle.pdac.phase2` was verified
absent and the successor label `uk.lukeroyle.pdac.standing.v1` was registered to
`pdac-standing-v2/control scheduled-cycle`, interval 900 seconds, background
priority, no RunAtLoad. Code and source revision, current pilot result and
household health passed the activation gate. The v1 pilot is paused and has no
schedule. Rollback restores only the preserved original finite worker after
ownership and integrity checks.

The first natural cycle was observed at **16:32:05 UK time**, after 912 seconds
of read-only observation. Launchd runs increased **0 → 1**, last exit code was
0, and cycle 6 recorded `trigger=launchd` on the installed revision. It
**automatically admitted MED:40848256** for the next dependency-source
qualification and **independently verified the previously queued Dilly Table 1
metadata assignment**. No manual submit, dispatch or kickstart occurred during
the observation. This was useful queued work, not an idle launch.

Final observed counts: **seven admissions; six verified real metadata
qualifications (one inherited, five executed by v2); one queued qualification;
one completed natural cycle; zero real idle cycles; zero new scientific
replications; zero live unattended model turns**. The dedicated submission-path
fixture contributed one verified synthetic numerical job plus one legacy
fixture setup job; none is included in those real counts. The broader software
suite separately contains 107 tests and 18 subtests.

[Actual timer receipt](evidence/standing-20261129/active-v2/natural-cycle.json),
[final status](evidence/standing-20261129/active-v2/runtime-status.json),
[qualification results](evidence/standing-20261129/active-v2/qualification-results.json),
[counts and boundaries](evidence/standing-20261129/active-v2/acceptance-counts.json).
The original schedule remains absent, and the old benchmark remains at one
verified attempt. Latest worker pre/post household probes passed.
The [independent natural-cycle audit](evidence/standing-20261129/natural-cycle-independent-review.json)
reconciles the timer, job, manifest, raw metadata checksum and result.
[Exact installed revision review binding](evidence/standing-20261129/v2-review-binding.json).

No live unattended model turn took place. Subscription authentication was
observed via read-only app-server RPCs, but the visible catalogue did not verify
`gpt-6.2-sol`, and its applicable meter mapping remains unknown. The returned
weekly window, identified by 10,080-minute duration and reset time, had 0%
remaining. The production lane is paused independently of deterministic work;
it has no turn transport or paid fallback. The service cannot reserve capacity
against interactive use or guarantee a £0 overage path. Fresh readings are
retried automatically; synthetic fixtures exercise attempted-turn reservation,
rolling limits, timeout/failure accounting, redaction and structured output.

Daily discovery is next due **30 November 2026 at 00:00 UK time**. Normal cycles
advance already-known leads as the executable queue becomes low. The schedule
requires a logged-in, awake Mac. A weekly local digest bundles source changes,
results, blockers and conditional owner decisions; it sends no external message.
Only merging, publication and concrete work in the reserved scientific/access/
method/spend/contact classes require Luke. Routine discovery needs no new prompt.
