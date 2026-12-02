# Approved commissioning stopped; activation not accepted

Luke's `Approved` authorised the exact staged package at
`571c8975be95801bdab2b27b7d1e8f82a7ce2bea`. Preparation succeeded, but the single
commissioning cycle was **partial**. The frozen control returned `failed_paused`;
the reviewed stop path subsequently confirmed quiescence and schedule absence.
Conditional activation and natural-cycle acceptance were **not performed**.
The one-use disposition is consumed. A healthy job postflight does not override
the failed cycle or release a durable pause.

This is a later operational record, not a revision of the original
[scientific milestone](milestone-2026-12-02.md) or
[approved release package](worker-release-decision-2026-12-02.md).
GitHub records the owner's merge of PR #9 at **10:18:45 UTC**, merge
`17227360f5004094ee63f7834b2f2e04346cea7d`. Its tree equals the approved head.
The agent performed no merge. The installed snapshot remains bound to
`571c897`; this evidence-only follow-up does not replace it.

## What actually ran on the Mac

All times below are 2 December 2026, UK time (UTC).

| Time | Operation and observed result |
|---|---|
| 10:17 | Fresh read-only source, ledger, household, resource and ownership checks passed. v2 held 102 verified metadata jobs, one queued job and 102 attempts. |
| 10:18 | One `prepare_v2_successor.py --prepare` created the reviewed v3 snapshot, quiesced the exactly owned schedule and retained both ledgers, cursors, attempts, receipts and original holds. `prepared_paused`. |
| 10:20:05 | Independent preparation review passed: 810 prior evidence files, matching logical ledgers, all source/config bindings and original one-attempt RNA custody. |
| 10:20:39–10:24:25 | One `control commission --disposition` ran discovery cycle 152 and one eligible metadata qualification through the existing interface. Cycle `partial`; commissioning `failed_paused`. |
| 10:26 | One `control commission-stop` returned `commissioning_stopped_paused`, `quiescent=true`, `schedule_absent=true`. |
| 10:28–10:31 | Read-only terminal audit and independent review confirmed retained holds, verified result identity and preserved prior custody, with the empty-WAL inventory caveat below. |

The exact command forms are in the approved package; executed inputs and
identities are retained in [owner disposition](evidence/commissioning-20261202/owner-disposition.json),
[preparation receipt](evidence/commissioning-20261202/preparation-execution.json),
[commission receipt](evidence/commissioning-20261202/commission-output.json) and
[stop receipt](evidence/commissioning-20261202/commission-stop.json).
All three commands exited zero; their **semantic statuses**, not shell exit codes,
determine acceptance. No resume, installation, kickstart, manual scientific job,
retry, replacement runtime or legacy rollback followed the failed pilot.

## Why commissioning failed

[Cycle 152](evidence/commissioning-20261202/cycle-152.json) and the
[independent terminal review](evidence/commissioning-20261202/terminal-independent-review.json)
retain four search `TimeoutError` events: PCR-002 recent, PCR-004 backfill,
PCR-002 backfill and PCR-001 backfill. Three source lookups also timed out.
The methods watch classified a PMC6936689 HTTP 200 response as
`provider_browser_challenge`; it downloaded no attachments. That receipt retains
a digest rather than the raw challenge body, so the detector classification
cannot be independently reparsed. These observations do not establish a network
or remote-provider root cause.

Five search receipts succeeded; the remaining PCR-005 backfill had no pending
window. Discovery recorded ten new leads and one changed source. These are
discovery records, not biological replications. The overall partial status failed
the prospective commissioning requirement even though one job verified and its
postflight was healthy. The historical v2 household subcheck remains unknown;
this attempt neither reconstructs nor resolves it.

## The one verified result and source follow-up

The selected PCR-001 job qualified public metadata for **MED:42632864**, Kumano
et al., DOI [10.1038/s41416-026-03577-w](https://www.nature.com/articles/s41416-026-03577-w).
Selection/spec identity was recorded before the transactional claim. Its sole
attempt took 2.198 seconds and verified. The primary Python reader and independent
SQLite reader agreed on retained metadata and its semantic hash; the independent
review checked protocol, input, manifest, provider receipt, prospective lock and
output identity without redispatch or a live source request.

| Identity | SHA-256 |
|---|---|
| Selected job/spec | `e794d9d9c554996fe9a8b254ae28d71b72c79f57ab677aff69cf1570f600b26e` |
| Input, 12,592 bytes | `7cdc4431d41b61a2e88ca55b9f9ce975defd2e5919c75b2e73255b0c5b03b08b` |
| Output | `ef59af1443df7ae12fe269df9f56118bc5c5783bd32d7b85ad5b8662ff3ac348` |

A bounded [source review](evidence/commissioning-20261202/new-lead-review.json),
independently [checked against primary methods](evidence/commissioning-20261202/new-lead-primary-check.json),
found a Moffitt subtype score using 25 basal-like and 25 classical genes, with
summed basal z-scores minus summed classical z-scores. This different cohort and
score do not resolve the original 130-gene GEM transform, development target or
complete expression for the same 38 external specimens. The paper names
GSE283850 and author code; neither measurement arrays nor code was opened.
Current GEO public access remains unverified. Article metadata is not a file-level
reuse decision. PCR-001 eligibility and masked external responses remain unchanged.
Reopening requires evidence connecting the original score/code/input identity,
or a separately reviewed prospective question for this different cohort.

There is **no new biological result, held-out test, numerical scientific method,
licence decision or RNA rerun**. PCR-002–005 retain the substantive conclusions
and unresolved premises in the merged scientific milestone.

## Retained state and next permitted work

At the terminal observation:

| Runtime | Verified / queued / attempts | Hold |
|---|---|---|
| v3 | 103 / 1 / 103 | `commissioning_failed`; durable failed commissioning marker |
| v2 | 102 / 1 / 102 | Original `postflight_health` |
| Original finite worker | One RNA result; four blocked streams; one attempt | Original `operator_pause` |

Both owned launchd registrations and plists are absent; there is no active
consumer, unfinished attempt or scheduled automatic research time. v3's
`pilot_verified=1` describes the verified metadata job, **not** accepted
commissioning. The durable failed marker blocks ordinary resume.
The existing A398769 exclusion, resource limits and Home Assistant/VM/collector
checks were retained. Postflight and fresh household probes passed. The unattended
model lane remains paused with zero calls and **£0 additional spend**; its usage
telemetry remains unavailable, so the shared reserve is not treated as capacity.

All pre-existing database/WAL byte hashes, logical custody, old source files and
810 evidence files were preserved. The full file inventory is **not identical**:
two previously absent, zero-byte v2 WAL sidecars now exist. The independent
[preservation addendum](evidence/commissioning-20261202/terminal-independent-review.json)
records their empty-file hashes; neither was deleted. The 142 imported files,
completed Lean reproduction and original LockedDesign single attempt remain intact.

This follow-up changes evidence only. The approved executable suite already passed
162 tests plus 18 subtests; it was not rerun unchanged. The new receipt verifier
checks copied evidence bytes and cross-receipt identities offline. It is an audit,
not another qualification or live acceptance test. Initial contract-digest and
source-review output-label corrections are retained alongside their corrected
versions; neither changes the authority or scientific conclusion.

The next action requiring no owner decision is offline review of retained failure
evidence and preparation of a bounded recovery proposal; source/theorem review
also remains permitted. It can start immediately in a future interactive session,
but no unattended action is scheduled. A new live attempt requires a **separate,
complete reviewed recovery decision**. The consumed approval permits neither a
retry nor successor substitution. There is no scientific analysis ready for
numerical approval on the currently inspected inputs. Merging this follow-up and
external scientific publication remain Luke's decisions.
