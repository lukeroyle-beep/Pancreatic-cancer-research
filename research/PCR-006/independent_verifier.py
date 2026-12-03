"""Independent PCR-006 mathematical verifier; manufactured count grids only.

This file was implemented before inspecting analysis.py. It inverts the beta
CDF with mpmath, rather than reusing the primary binomial-tail computation.
No participant inputs, network calls, random sampling or approval switch exist.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import platform
from functools import lru_cache
from pathlib import Path

import mpmath as mp

if mp.__version__ != "1.3.0":
    raise RuntimeError("Use the approved environment: mpmath==1.3.0 is required")

ROOT = Path(__file__).resolve().parent
DPS = 50
BISECTIONS = 80
TOLERANCE = 1e-12
PLANNING_SIZES = (1, 5, 7, 10, 15, 20, 30, 40, 44, 60, 100, 200, 400)


def _beta_quantile(q: mp.mpf, a: int, b: int) -> mp.mpf:
    left, right = mp.mpf(0), mp.mpf(1)
    for _ in range(BISECTIONS):
        mid = (left + right) / 2
        if mp.betainc(a, b, 0, mid, regularized=True) < q:
            left = mid
        else:
            right = mid
    return (left + right) / 2


def cp_reference(k: int, n: int) -> tuple[float, float] | None:
    """Two-sided equal-tailed 95% Clopper-Pearson limits, no data ingestion."""
    if type(k) is not int or type(n) is not int or n < 0 or k < 0 or k > n:
        raise ValueError("Require integer counts with 0 <= k <= n")
    if n == 0:
        return None
    return _cp_cached(k, n)


@lru_cache(maxsize=4096)
def _cp_cached(k: int, n: int) -> tuple[float, float]:
    if k > n / 2:
        lower, upper = cp_reference(n - k, n)
        return (1.0 - upper, 1.0 - lower)
    with mp.workdps(DPS):
        alpha_half = mp.mpf("0.025")
        lower = mp.mpf(0) if k == 0 else _beta_quantile(alpha_half, k, n-k+1)
        upper = mp.mpf(1) if k == n else _beta_quantile(1-alpha_half, k+1, n-k)
        return (float(lower), float(upper))


def known_case_checks() -> dict:
    expected = {
        (0, 1): (0.0, 0.975),
        (1, 1): (0.025, 1.0),
        (0, 10): (0.0, 1.0 - 0.025 ** 0.1),
        (10, 10): (0.025 ** 0.1, 1.0),
        (1, 10): (0.0025285785444617848, 0.4450161170281954),
        (5, 10): (0.18708602844739852, 0.8129139715526015),
        # NIST published worked example: 20 successes in 25 trials.
        (20, 25): (0.592962, 0.9316878),
    }
    observed = []
    for (k, n), limits in expected.items():
        result = cp_reference(k, n)
        tolerance = 1e-6 if (k, n) == (20, 25) else TOLERANCE
        assert max(abs(a-b) for a,b in zip(result, limits)) < tolerance
        observed.append({"k": k, "n": n, "limits": result, "tolerance": tolerance})
    assert cp_reference(0, 0) is None
    for k,n in ((True,1),(0,False),(-1,1),(2,1),(0,-1),(1.0,1)):
        try:
            cp_reference(k,n)
        except ValueError:
            pass
        else:
            raise AssertionError("Malformed count accepted")
    return {"status": "pass", "known_cases": observed, "zero_denominator": "undefined"}


def precision_tables() -> tuple[list[dict], list[dict]]:
    all_rows = []
    summaries = []
    for n in sorted(set(range(1,45)) | set(PLANNING_SIZES)):
        rows = []
        for k in range(n+1):
            lower,upper = cp_reference(k,n)
            row = {"n":n,"k":k,"proportion":k/n,"lower_95":lower,
                   "upper_95":upper,"width":upper-lower}
            rows.append(row)
            all_rows.append(row)
        widest = max(row["width"] for row in rows)
        summaries.append({"n":n,"zero_event_upper_95":rows[0]["upper_95"],
                          "maximum_width":widest,
                          "maximum_width_k":[r["k"] for r in rows if abs(r["width"]-widest)<1e-14],
                          "within_published_candidate_ceiling":n <=44})
    return all_rows,summaries


def write_report() -> dict:
    checks = known_case_checks()
    all_rows,summaries = precision_tables()
    with (ROOT/"precision-all-counts.csv").open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    source_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output={"schema_version":1,"protocol":"PCR-006","classification":"prospective_count_grid_not_patient_results",
            "confidence_level":0.95,"method":"equal-tailed Clopper-Pearson via independent beta-CDF inversion",
            "alpha_each_tail":0.025,"zero_denominator":"no estimate or interval",
            "independent_implementation":True,"mpmath":"1.3.0","python":platform.python_version(),
            "decimal_digits":DPS,"bisection_steps":BISECTIONS,"randomness":"none",
            "verifier_sha256":source_hash,"known_case_checks":checks,
            "grid_rows":len(all_rows),"summaries":summaries}
    (ROOT/"precision.json").write_text(json.dumps(output,indent=2)+"\n")
    selected=[r for r in summaries if r["n"] in PLANNING_SIZES]
    lines=["# PCR-006 prospective precision", "", "Status: planning calculation only, before any permitted patient-data execution. These are every possible integer count, not study outcomes. No randomness is used.", "",
           "The reported 44 higher-dose pairs are only a candidate ceiling. Independent identity, baseline-negative status, acquired-resistance eligibility, dosing and amplification evaluability may reduce the denominator, including to zero. Values above 44 illustrate the size of a different future study; they do not authorize recruitment, pooling or additional data acquisition.", "",
           "The single primary interval is an equal-tailed, two-sided 95% Clopper–Pearson interval. For 0<k<n its endpoints are Beta quantiles B⁻¹(0.025;k,n−k+1) and B⁻¹(0.975;k+1,n−k); endpoint conventions are lower=0 for k=0 and upper=1 for k=n. For n=0, no estimate or interval is defined. This is the exact binomial construction described by [NIST](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm); its [20/25 worked example](https://itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm) is a separate numeric check. Sources observed 2026-12-03. Exact refers to the statistical construction, with numerical inversion to floating-point output.", "",
           "The calculation enumerates every k=0,…,n for each n=1,…,44 and for the listed larger n. The worst width is obtained from that enumeration, not assumed from a normal approximation. Half of the total width is only a size summary; the exact interval need not be symmetric around k/n.", "",
           "| Eligible n | Widest 95% interval, percentage points | Zero-event upper limit | Claim this size can support |", "|---:|---:|---:|---|" ]
    for row in selected:
        n=row["n"]
        claim=(f"A selected-sample descriptive proportion with worst total interval width {100*row['maximum_width']:.1f} pp; "
               f"if k=0, the two-sided interval still permits up to {100*row['zero_event_upper_95']:.1f}%.")
        if n>44:
            claim="Hypothetical future independent sample only. "+claim
        lines.append(f"| {n} | {100*row['maximum_width']:.2f} | {100*row['zero_event_upper_95']:.2f}% | {claim} |")
    ceiling=next(row for row in summaries if row['n']==44)
    lines.extend(["",f"At the maximum candidate ceiling n=44, the widest interval spans {100*ceiling['maximum_width']:.2f} percentage points. Even zero detected events permits an upper limit of {100*ceiling['zero_event_upper_95']:.2f}%. This protocol can at most support a coarse descriptive estimate in the selected, assay-evaluable progression sample. It cannot establish biological absence, a rare-event ceiling of 5%, a stable population incidence, causality, allele specificity, comparative dose effects or therapeutic efficacy.", "",
                  "No minimum n has been approved. A human reviewer must approve the acceptable precision and exact permitted input set before execution; an inadequate n produces a negative feasibility conclusion rather than expansion or endpoint change.", "",
                  "Binomial coverage assumes independent participant units and a common probability for the described population. Assay versions, dose histories, treatment histories and outcome-related evaluability may violate homogeneity or selection assumptions; the interval does not correct measurement error, informative missingness, convenience sampling or uncertainty in the denominator. Complete-case k/n, participant flow and prespecified missingness bounds must be reported together. Sensitivity results will be descriptive and will not be searched for narrow intervals or significance.", "",
                  "Reproduce with the existing approved environment (no installation):", "", "```sh", "/Users/lukesmacminim41/Research/environments/phase1/bin/python -B research/PCR-006/independent_verifier.py --write-report", "```", "",
                  "`precision-all-counts.csv` retains every enumerated limit; `precision.json` records the method, dependency versions, known-case checks and verifier digest. The independent verifier uses mpmath 1.3.0 regularized incomplete-beta CDF inversion at 50 decimal digits with 80 bisections. It was implemented before reading the primary binomial-tail code. Both use mathematical manufactured counts only. Agreement is a software check, not independent clinical validation.", ""])
    (ROOT/"precision.md").write_text("\n".join(lines))
    return {"status":"pass","grid_rows":len(all_rows),"verifier_sha256":source_hash}


def verify_primary() -> dict:
    # Fixed local code import only; no caller-selected paths or input tables.
    primary_bytes=(ROOT/"analysis.py").read_bytes()
    spec=importlib.util.spec_from_file_location("pcr006_primary",ROOT/"analysis.py")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    errors=[]
    count=0
    for n in range(1,45):
        for k in range(n+1):
            actual=module.exact_binomial(k,n)
            expected=cp_reference(k,n)
            error=max(abs(a-b) for a,b in zip(actual,expected))
            errors.append(error)
            assert error<TOLERANCE,(k,n,actual,expected)
            count+=1
    assert module.exact_binomial(0,0)==[None,None]
    stress_cases=[]
    for k,n in ((0,500),(1,500),(250,500),(499,500),(500,500)):
        expected=cp_reference(k,n)
        actual=module.exact_binomial(k,n)
        error=max(abs(a-b) for a,b in zip(actual,expected))
        assert error<TOLERANCE,(k,n,actual,expected)
        errors.append(error)
        stress_cases.append({"k":k,"n":n,"maximum_absolute_difference":error})
    if (ROOT/"analysis.py").read_bytes()!=primary_bytes:
        raise RuntimeError("Primary implementation changed during verification; no receipt written")
    result={"status":"pass","comparisons":count,"count_grid":"every k=0..n for n=1..44", "additional_n500_stress_cases":stress_cases,
            "maximum_absolute_difference":max(errors),"absolute_tolerance":TOLERANCE,
            "primary_sha256":hashlib.sha256(primary_bytes).hexdigest(),
            "verifier_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "known_case_checks":known_case_checks(),"randomness":"none"}
    (ROOT/"independent-verification.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-report",action="store_true")
    parser.add_argument("--verify-primary",action="store_true")
    args=parser.parse_args()
    results={"known_cases":known_case_checks()}
    if args.write_report:
        results["report"]=write_report()
    if args.verify_primary:
        results["independent_verification"]=verify_primary()
    print(json.dumps(results,indent=2))
