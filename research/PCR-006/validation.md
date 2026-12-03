# PCR-006 validation and resource evidence

Preparation validation passed on 3 December 2026. All numerical values here are
synthetic software controls or prospective mathematical count grids. No patient
data was acquired or analysed. This does not authorize clinical execution.

Run from the repository root with the existing approved environment:

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B research/PCR-006/validate_preparation.py
```

The runner pins Python 3.13.15 and compares every installed package with
`environment-lock.txt`, also checking the direct dependency pins. No dependency
was installed. The Python executable SHA-256 matches the previously retained
Phase 1 environment receipt. `environment.json` records package versions, binary
hash, platform, free space, thread limits and base revision. All code is
single-process/sequential with numerical-library threads limited to one; no
randomness or seed is used. Each validation command has a 180-second timeout.

- **82 synthetic tests passed.** Coverage includes positive/negative/failure calls,
  missing baseline sensitivity, per-timepoint rule/version/coverage/QC gaps,
  duplicate patients and specimens, cross-patient aliases/specimen collisions,
  repeated timepoints, baseline amplification, within-range and lower doses,
  documented interruptions, postprogression exposure, null timing/linkage,
  unknown eligibility/outcomes, malformed types/dates/NaN, selection invariance,
  no-data intervals, hash-bound fixtures and disabled patient entrypoints.
- **1,034 independent interval comparisons passed:** every integer `k=0..n` for
  `n=1..44`, plus five extreme/central `n=500` stress cases. Largest absolute
  difference was 1.11e-16, within 1e-12. The verifier
  was written independently using beta-CDF inversion at 50 decimal digits; the
  primary kernel uses standard-library binomial-tail inversion. Known analytic
  boundary cases and an external NIST example were checked. This verifies
  numerical implementation, not independent biological evidence.
- The prospective report enumerates all **1,798** possible counts for `n=1..44`
  and illustrative future sizes 60, 100, 200 and 400. Future sizes confer no input
  or pooling authority. See `precision.md` and `precision-all-counts.csv`.
- Default patient execution refuses, and the only CLI numerical mode uses the
  pinned invented fixture. Unknown identity suppresses estimates and all bounds;
  flow labels remain provisional. Confirmed selected-baseline positives cannot
  enter the missingness sensitivity risk set, even with other unknown eligibility.
- **539 baseline files verified unchanged** against main
  `a5d5281c7641055ff3c78546e6557311893dccdf`. The document registry retains every
  original byte and appends PCR-006. No executable registry, worker, scheduler,
  scientific endpoint, job custody, hold or resource policy was changed.

The complete command receipts and source/document hashes are in
`validation-evidence.json`; interval checks also bind primary/verifier hashes in
`independent-verification.json`. These hashes identify tested bytes even where
`environment.json` records the base commit preceding the preparation commit.
Review/validation prose and receipts are excluded from self-referential hash
sets. Independent review separately binds the final preparation artifacts.

| Synthetic command | Wall seconds | Child CPU seconds | Session child peak RSS, MB |
|---|---:|---:|---:|
| Synthetic pytest | 0.466 | 0.458 | 43.11 |
| Bundled fixture CLI | 0.060 | 0.058 | 43.11 |
| Precision plus independent verifier | 12.293 | 12.280 | 43.11 |

Peak RSS is the maximum across child processes observed in this validation
session, not isolated per-command peaks. The preparation tree was
349,794 bytes at measurement, below 250 MB; free space exceeded
30 GB and sampled child RSS stayed below 1 GB. This bounded synthetic benchmark
is not a clinical-resource prediction or a hard operating-system quota. No GPU,
raw-sequencing pipeline, paid service or new unattended model allowance was used.

## Negative checks and limits

The existing broad `phase2/tests` suite is **not certified passed** in this sandbox.
The first attempt emitted failure markers then ended with exit 143 and no final
summary. A bounded `-x` diagnostic run stopped after 250 passes and 13 subtests:
Snakemake could not create its normal macOS cache directory (PermissionError,
errno 1), so an existing fixture dispatch returned blocked. The same unchanged
code is byte-verified against main. `regression-limitations.json` records the
failure and diagnostic-output hash. The cause of the first run's termination is
unconfirmed. No runtime/cache permissions or unrelated production code were
changed to bypass this constraint, and no full-suite success is claimed.

Those legacy tests used temporary invented fixture runtimes, not installed
workers or patient inputs. The new PCR-006 runner does not import or invoke the
operational worker. A sandbox process-list probe was also unavailable; no live
worker/host-health audit is inferred. Preservation concerns source bytes and the
absence of operational mutations by this task.

Public source qualification has unresolved clinical sharing-policy, file-rights,
identity, dose/timing and amplification-specific assay gates. Incidental public
article exposure is disclosed in `prior-knowledge.md`; no claim of complete
patient-level blinding is made. Human scientific review remains required before
publication, and clinical acquisition/execution requires separate frozen inputs,
assay rules, precision acceptance and bounded authority. The draft PR remains
unmerged.
