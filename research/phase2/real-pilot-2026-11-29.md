# First real Phase 2 pilot — 29 November 2026

The existing finite real workflow is enabled. PCR-005 passed its first attempt;
PCR-001–004 remain blocked with zero attempts. The user LaunchAgent
`uk.lukeroyle.pdac.phase2` is registered at a 900-second interval and currently
has no eligible work. It cannot create assignments or resolve scientific gates.
No original biological findings or therapeutic claims follow from this pilot.

## Authorization and immutable methods

After PR #4 merged at `b845b82883f07012ad8a0f0c2a9fa0416bb05919`, Luke instructed:
“PR 4 now merged. Please initiate the real research workflow.” This released the
operational pause on 29 November 2026. The instruction was retained in the
runtime's [release attestation](evidence/real-pilot-20261129/pause-release.json).

The existing runtime executed reviewed source
`6a45a0516929bac3cd594d8681cbbb8546e216d9`. No runtime code, scientific gate,
analysis method, endpoint, exclusion, seed or package was changed. Protocol
`pcr005-archived-v1` was committed before acquisition in merged PR #4; its
SHA-256 is `ef751c8d5953635068cded5058b6f2ea26d3bd2cb8a14f25d4dd148e213c20d4`.
The [source and environment inventory](evidence/real-pilot-20261129/environment-and-source.json)
records Python 3.13.15, Snakemake 9.27.2, all package versions, interpreter and
requirements hashes, 19 snapshot hashes and single-thread library limits.

The prespecified check was whether the archived binary success endpoint
reproduces the reported rounded 73% Locked+ and 45% random rates within
0.5 percentage points. All paired draws, including ties and failures, remain
in the denominator. No outcome-driven exclusions or subgroup tests were added.
This is a re-tabulation of archived predictions under the
[locked protocol](pcr005-protocol.md), not a new folding run.

## Source and aggregate result

Input: [LockedDesign 1.0.0](https://doi.org/10.5281/zenodo.20266458),
`Results.csv`, 1,039,675 bytes; SHA-256
`e8d326a068dcebced14ca727869d1323405b37da26020e913b6c4ac0370a14cd`.
The fixed versioned download matched the required digest and size. Its raw
sequence-bearing contents remain outside Git in the existing runtime cache;
[provenance and declared terms](evidence/real-pilot-20261129/input-provenance.json)
are retained. The published comparison is in Boury, Bulteau and Ponty,
[WABI 2026, section 5 and Figure 9](https://doi.org/10.4230/LIPIcs.WABI.2026.12).

All 3,920 rows formed 1,960 complete paired draws over 1,884 distinct structures
and 49 parameter cells. No unresolved or missing outcome was observed.

| Archived method | Successes / paired draws | Success rate | Published rounded rate |
|---|---:|---:|---:|
| Locked+ (`locked2C`) | 1,432 / 1,960 | 73.061224% | 73% |
| Random (`rndC`) | 879 / 1,960 | 44.846939% | 45% |

Both rates meet the prespecified rounding comparison. The paired contingency
table is: both successful 870; Locked+ only 562; random only 9; neither 519.
The mean paired difference is **28.214286 percentage points** (exactly 395/14).
Equal weighting of the 1,884 distinct structures gives **29.325902 points**
(exactly 27625/942). These are computational benchmark effects.

| Prespecified uncertainty calculation | 95% percentile interval, percentage points |
|---|---:|
| Primary: structure clusters, paired draw estimand | 26.220984 to 30.180143 |
| Equal-weight distinct structures | 27.176221 to 31.475584 |
| Seed-block sensitivity | 25.306122 to 31.327806 |
| Parameter-cell-block sensitivity | 21.173469 to 35.306122 |

Each uses 2,000 replicates, with seeds 20261129, 20261130, 20261131 and
20261132 respectively. There are 76 repeated target draws, 34 structures reused
across cells and 40 seeds reused across all 49 cells. These conditional intervals
do not establish population inference or eliminate arbitrary crossed dependence.
No interval was selected for being narrower, and no subgroup significance family
was introduced. This fixed synthetic grid is not a biological target sample.

Independent signed-boundary checks found 349 Locked+ and 467 random outcomes
at −5, and **zero at +5 for each method**. These are censored boundary values,
not exact energy gaps. Six Locked+ and 79 random ties count as failures. No
mean energy, ensemble probability or stability claim is made.

The [full aggregate result](evidence/real-pilot-20261129/result.json) has SHA-256
`54688aa8f4543acb5e395aa03502d58b6640cd38af1d69ab83cb3b2f9727a57e`.
The runtime's separate Python and SQLite readers agreed on counts, paired cells,
successes and both effects; its historical integrity checker also passed.
An additional independent standard-library audit used exact rational arithmetic
without importing the production analysis code. Its
[script](evidence/real-pilot-20261129/independent-audit.py) and
[receipt](evidence/real-pilot-20261129/independent-audit.json) retain the command,
environment and checks. Bootstrap intervals were inspected against the locked
implementation, not independently rerun. All readers use the same archive;
none supplies independent biological or held-out validation.

## Actual execution and service preservation

The [batch receipt](evidence/real-pilot-20261129/batch.json) records one attempt,
5.201 seconds elapsed, 2.002 child CPU-seconds, 170,934,272 bytes peak sampled
RSS and 43,663,126,528 minimum sampled free bytes. The ledger's elapsed accounting
is 5.202290 seconds; it differs slightly from the batch timestamp boundary.
There were zero background model calls and £0 additional worker spend.

Home Assistant's HTTP marker, its running VM and the collector delivery-freshness
probe passed before and after the pilot and after activation. All four retained
household configuration hashes match the pre-run baseline. The frozen runtime
configuration, source and environment hashes remain unchanged. These are service
and configuration observations, not claims about physical device outcomes.

Only after the real result was verified and a fresh health gate passed was the
existing user LaunchAgent installed. Readback confirms background priority,
900-second interval and `RunAtLoad=false`. A second **manual** dispatch returned
`idle`, with identical result SHA-256, nanosecond mtime and attempt count of one.
At registration readback, launchd recorded zero timer-triggered runs; this receipt
does not claim a timer execution or operation through logout, sleep or shutdown.
The worker remains enabled and idle; no continuous analysis is in progress.

Evidence: [before](evidence/real-pilot-20261129/before.json),
[pilot health](evidence/real-pilot-20261129/health.json),
[after](evidence/real-pilot-20261129/after.json),
[launchd readback](evidence/real-pilot-20261129/launchd.json),
[no-op verification](evidence/real-pilot-20261129/noop.json), and
[final ledger](evidence/real-pilot-20261129/status-final.json).

## Remaining scientific work and review

| Stream | Retained blocker / next assignment |
|---|---|
| PCR-001 | Recover permitted complete expression for the same 38 samples and resolve all 130 genes and normalisation before a development-only target is locked. |
| PCR-002 | Identify an adequate donor-disjoint PDAC cohort with measured CDS1 expression and CDS2 outcomes. |
| PCR-003 | Qualify the adagrasib cohort's baseline/progression pairing, assay evaluability, rights and precision. |
| PCR-004 | Qualify actual combination measurements, doses, controls, replicates and the exact published interaction calculation. |
| PCR-005 | Archived-output replication complete; any further experiment needs a separately reviewed protocol and versioned runtime. |

No new RNA sequences were designed and no held-out drug responses were read.
Human scientific review remains required before publication. The report and
receipts are submitted as a draft PR, with no merge requested. Existing
[scientific gates](scientific-gates.md) continue to govern further work.

Rollback uses the existing runtime's `control pause` and `control uninstall`;
retain its ledger, input, output and health evidence. Other research programmes,
household services and the Phase 1 environment were not modified.
