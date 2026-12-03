# PCR-006 prospective precision

Status: planning calculation only, before any permitted patient-data execution. These are every possible integer count, not study outcomes. No randomness is used.

The reported 44 higher-dose pairs are only a candidate ceiling. Independent identity, baseline-negative status, acquired-resistance eligibility, dosing and amplification evaluability may reduce the denominator, including to zero. Values above 44 illustrate the size of a different future study; they do not authorize recruitment, pooling or additional data acquisition.

The single primary interval is an equal-tailed, two-sided 95% Clopper–Pearson interval. For 0<k<n its endpoints are Beta quantiles B⁻¹(0.025;k,n−k+1) and B⁻¹(0.975;k+1,n−k); endpoint conventions are lower=0 for k=0 and upper=1 for k=n. For n=0, no estimate or interval is defined. This is the exact binomial construction described by [NIST](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm); its [20/25 worked example](https://itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm) is a separate numeric check. Sources observed 2026-12-03. Exact refers to the statistical construction, with numerical inversion to floating-point output.

The calculation enumerates every k=0,…,n for each n=1,…,44 and for the listed larger n. The worst width is obtained from that enumeration, not assumed from a normal approximation. Half of the total width is only a size summary; the exact interval need not be symmetric around k/n.

| Eligible n | Widest 95% interval, percentage points | Zero-event upper limit | Claim this size can support |
|---:|---:|---:|---|
| 1 | 97.50 | 97.50% | A selected-sample descriptive proportion with worst total interval width 97.5 pp; if k=0, the two-sided interval still permits up to 97.5%. |
| 5 | 80.06 | 52.18% | A selected-sample descriptive proportion with worst total interval width 80.1 pp; if k=0, the two-sided interval still permits up to 52.2%. |
| 7 | 71.70 | 40.96% | A selected-sample descriptive proportion with worst total interval width 71.7 pp; if k=0, the two-sided interval still permits up to 41.0%. |
| 10 | 62.58 | 30.85% | A selected-sample descriptive proportion with worst total interval width 62.6 pp; if k=0, the two-sided interval still permits up to 30.8%. |
| 15 | 52.15 | 21.80% | A selected-sample descriptive proportion with worst total interval width 52.1 pp; if k=0, the two-sided interval still permits up to 21.8%. |
| 20 | 45.61 | 16.84% | A selected-sample descriptive proportion with worst total interval width 45.6 pp; if k=0, the two-sided interval still permits up to 16.8%. |
| 30 | 37.41 | 11.57% | A selected-sample descriptive proportion with worst total interval width 37.4 pp; if k=0, the two-sided interval still permits up to 11.6%. |
| 40 | 32.40 | 8.81% | A selected-sample descriptive proportion with worst total interval width 32.4 pp; if k=0, the two-sided interval still permits up to 8.8%. |
| 44 | 30.88 | 8.04% | A selected-sample descriptive proportion with worst total interval width 30.9 pp; if k=0, the two-sided interval still permits up to 8.0%. |
| 60 | 26.39 | 5.96% | Hypothetical future independent sample only. A selected-sample descriptive proportion with worst total interval width 26.4 pp; if k=0, the two-sided interval still permits up to 6.0%. |
| 100 | 20.34 | 3.62% | Hypothetical future independent sample only. A selected-sample descriptive proportion with worst total interval width 20.3 pp; if k=0, the two-sided interval still permits up to 3.6%. |
| 200 | 14.27 | 1.83% | Hypothetical future independent sample only. A selected-sample descriptive proportion with worst total interval width 14.3 pp; if k=0, the two-sided interval still permits up to 1.8%. |
| 400 | 10.02 | 0.92% | Hypothetical future independent sample only. A selected-sample descriptive proportion with worst total interval width 10.0 pp; if k=0, the two-sided interval still permits up to 0.9%. |

At the maximum candidate ceiling n=44, the widest interval spans 30.88 percentage points. Even zero detected events permits an upper limit of 8.04%. This protocol can at most support a coarse descriptive estimate in the selected, assay-evaluable progression sample. It cannot establish biological absence, a rare-event ceiling of 5%, a stable population incidence, causality, allele specificity, comparative dose effects or therapeutic efficacy.

No minimum n has been approved. A human reviewer must approve the acceptable precision and exact permitted input set before execution; an inadequate n produces a negative feasibility conclusion rather than expansion or endpoint change.

Binomial coverage assumes independent participant units and a common probability for the described population. Assay versions, dose histories, treatment histories and outcome-related evaluability may violate homogeneity or selection assumptions; the interval does not correct measurement error, informative missingness, convenience sampling or uncertainty in the denominator. Complete-case k/n, participant flow and prespecified missingness bounds must be reported together. Sensitivity results will be descriptive and will not be searched for narrow intervals or significance.

Reproduce with the existing approved environment (no installation):

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B research/PCR-006/independent_verifier.py --write-report
```

`precision-all-counts.csv` retains every enumerated limit; `precision.json` records the method, dependency versions, known-case checks and verifier digest. The independent verifier uses mpmath 1.3.0 regularized incomplete-beta CDF inversion at 50 decimal digits with 80 bisections. It was implemented before reading the primary binomial-tail code. Both use mathematical manufactured counts only. Agreement is a software check, not independent clinical validation.
