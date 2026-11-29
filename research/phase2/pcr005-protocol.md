# PCR-005 archived-output replication protocol

Revision `pcr005-archived-v1`, frozen before reading outcome distributions.
Prepared 29 November 2026 against main `b9831327c716a243c8f1837219733afd59623c44`,
which contains audited commit `c34d7fdf1b6be26cf4923bf7ebb81688e1db10c6`.
Commit this protocol before acquisition or analysis of `Results.csv`.
The real job remains paused; fixtures are invented software controls, not new
RNA findings. The already rebuilt Lean proof is outside this job.

## Sources, immutable input and rights

Use only [LockedDesign 1.0.0](https://doi.org/10.5281/zenodo.20266458),
`Results.csv`, 1,039,675 bytes, SHA-256
`e8d326a068dcebced14ca727869d1323405b37da26020e913b6c4ac0370a14cd`,
provider MD5 `fb335baf28a0a6d64c6d38bfc6f4472c`. The real reader requires
3,920 rows, 1,960 paired draws, 1,884 distinct dot-bracket targets and 49 cells;
any hash or count discrepancy stops the job. Check both `n` columns independently,
including agreement with the target's length. No author code is executed or
copied into this repository; no raw sequence-bearing table is committed.
The archive declares GPL-3.0-or-later; retain its terms with the external local
cache. This repository contains independently written readers and aggregate
reports only, not a relicensed copy of the archive.

Source-only inspection on 29 November retrieved the archive metadata, README,
`BuildResultsCsv.py`, `Instance.py` and `EnergyComputationAndFolding.py` into
memory. It did not retrieve `Results.csv` or the notebook with embedded outputs.
Inspection source hashes (SHA-256):

| Source in the versioned archive | Hash |
|---|---|
| `BuildResultsCsv.py` | `7235f5487a1f73a4ba69ddfabdfb20d87ee78a2253696303aeee607d9e153c31` |
| `Instance.py` | `051997aeb9a172ef72f154ce61d83da24a71645ac6e85655ba467003f7504cf9` |
| `EnergyComputationAndFolding.py` | `a1423ed646d920820d199536a18d269f2b40f2f9d63ec41dbb690dd91f1ad583` |
| `README.md` | `c888b4c6893ccb407cf878471a966378a2868ba92d2b57fa20fcab7030921d58` |

Download routes are version-specific, for example the
[endpoint implementation](https://zenodo.org/api/records/20266458/files/EnergyComputationAndFolding.py/content)
and [sampling/schema source](https://zenodo.org/api/records/20266458/files/BuildResultsCsv.py/content).

## Endpoint and exclusions

The [paper, section 5](https://doi.org/10.4230/LIPIcs.WABI.2026.12), defines
success as a unique Turner minimum matching the target, against distinct
non-pseudoknotted alternatives. Its signed energy difference is the alternative
minus target; positive indicates success. It uses ViennaRNA defaults and a
5 kcal/mol suboptimal window. This differs from the distance-three endpoint of
the [2025 paper](https://doi.org/10.1186/s13015-025-00278-6).

Primary outcome: archived `turner_design` exactly 0 or 1. Pair `locked2C`
(Locked+) with `rndC` (random) using `(param_counter, seed)`, require identical
`ss` and exactly one row per method. Every expected paired draw belongs in the
denominator, including ties and failures. Numerators are successes per method.
Report the four paired cells and `100 * (Locked successes − random successes) /
1960`, in percentage points. No exclusions based on performance, target size or
algorithm outcome. Singleton, duplicate-method and mismatched-target records
are integrity failures, not unpaired substitutes.

Archived `turner_ddg` provides a separate sign consistency check, parsed with
decimal arithmetic. Match the source's exact comparison: gap > 0 succeeds;
gap = 0 (including negative zero) is a tie and fails. Numerical tolerance is
zero for this re-tabulation; no rounding or threshold fitted to outcomes.
Missing/timeout/ambiguous/nonfinite records remain unresolved. Report their
counts and full-denominator identification bounds; withhold point estimates,
uncertainty and a reproduction-success verdict until adjudicated under a new
recorded decision. Do not silently use complete cases.

The source implementation returns either +5 or −5 when the enumerated set
does not supply both target and alternative. The paper discusses negative
censoring; the code additionally supplies the positive sentinel. Therefore
count both boundary values, retain their binary endpoint when sign-consistent,
and do not interpret either as an exact gap. No gap mean, ensemble probability,
partition function or RNA stability conclusion will be inferred. The deposited
README names Python 3.10 but does not pin ViennaRNA or all model defaults;
this is a re-tabulation of published predictions, not a folding reproduction
under a recovered thermodynamic environment.

## Dependence and uncertainty

Primary estimand: mean paired success difference over the published target
**draws**, including repeated structures. The fixed grid is not a random sample
of biological targets. Independently enumerate structure multiplicity, seed
reuse and cross-cell reuse. Source sampling code reuses seeds 100–139 in all
49 cells, so both structure and seed dependence are prespecified concerns.

Use 2,000 bootstrap replicates, seed 20261129, interpolated 2.5th/97.5th
percentiles. Primary conditional interval: sample distinct-structure clusters
with replacement, preserving every method pair and all draws of the selected
structure; use ratio of total paired differences to total draws. Report a
separate equal-weight-distinct-structure estimand (average each structure's
within-structure draw mean, then average structures), and its cluster interval.
Report separate seed-block and parameter-cell-block resampling sensitivities
(seeds 20261131 and 20261132); the equal-structure interval uses 20261130.
These alternatives diagnose assumptions; none removes arbitrary crossed
dependence or constitutes biological/population inference. Do not select the
narrowest interval. No exploratory subgroup claims are planned, so no family
of subgroup significance tests is introduced.

## Independent verification and interpretation

The primary path uses a list CSV reader and Python pair groups. The separate
path uses renamed duplicate headers, a dictionary reader and SQLite joins /
aggregation, without calling the primary parser or endpoint helper. Require
identical digest, counts, paired table and method successes, plus signed draw
and equal-weight-structure effects within 1e-10 percentage points; retain any
discrepancy as failure. The existing historical integrity checker is an
additional optional corroboration, with its environment separately recorded.

Only after the protocol is committed and the usage pause is released compare
each reproduced rate to the published rounded 73% and 45%. Prespecified
rounding compatibility is an absolute deviation below 0.5 percentage points;
report exact rates and differences even when incompatible. No result is known
from the current fixture work.

Synthetic controls require +20 percentage points for the five paired draws,
zero for equal structure weighting, exact tie failures, preserved timeout
counts, rejected singletons and wrong-sign contradictions, and −20 points
when method labels are exchanged. These are software checks only. An
independent rerun over the same published archive will establish computational
reproducibility, not new biological evidence, a full Turner theorem or
therapeutic efficacy.
