"""PCR-006 dormant kernel. Only invented synthetic records are accepted.

There is deliberately no patient-data loader, activation flag, download or worker
integration. Changing this boundary requires a separately reviewed implementation.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path
import sys

import jsonschema

HERE = Path(__file__).resolve().parent
DOI = "10.1038/s41591-026-04537-w"
SYNTHETIC_SHA256 = "fd6744f225c732302457b7f2b99d3c0ca55913f669c9f1d90a02f34870b6795f"


def exact_binomial(k: int, n: int) -> list[float | None]:
    """Two-sided 95% Clopper-Pearson, inversion of binomial tails.

    The computational envelope is n <= 500; verification exhausts n <= 44
    and checks boundary/central stress cases at 500. Endpoints are exact in the
    statistical sense; reported floats approximate roots to 80 bisections.
    """
    if type(k) is not int or type(n) is not int or not 0 <= k <= n <= 500:
        raise ValueError("integer counts must satisfy 0 <= k <= n <= 500")
    if n == 0:
        return [None, None]

    def tail(p: float, start: int, end: int) -> float:
        return math.fsum(math.comb(n, j) * p**j * (1-p)**(n-j)
                         for j in range(start, end+1))

    def invert(start: int, end: int, increasing: bool) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo+hi)/2
            if (tail(mid, start, end) < 0.025) == increasing:
                lo = mid
            else:
                hi = mid
        return (lo+hi)/2

    return [0.0 if k == 0 else invert(k, n, True),
            1.0 if k == n else invert(0, k, False)]


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def validate_document(document: dict) -> None:
    """Strict schema plus date/dose chronology; malformed input is fatal."""
    _canonical(document)  # Reject NaN/Infinity before any analysis.
    schema = json.loads((HERE / "eligibility.schema.json").read_text())
    jsonschema.Draft202012Validator(schema,
        format_checker=jsonschema.FormatChecker()).validate(document)
    if type(document["schema_version"]) is not int:
        raise ValueError("schema_version must be an integer")
    for patient in document["patients"]:
        if patient["line_of_therapy"] is not None and type(patient["line_of_therapy"]) is not int:
            raise ValueError("line_of_therapy must be an integer or null")
        start = date.fromisoformat(patient["start_date"]) if patient["start_date"] else None
        progression = date.fromisoformat(patient["progression_date"]) if patient["progression_date"] else None
        if start and progression and progression <= start:
            raise ValueError("progression must follow treatment start")
        next_date = patient["next_treatment_date"]
        if (patient["next_treatment_status"] == "date_known") != (next_date is not None):
            raise ValueError("next treatment date/status mismatch")
        if next_date and progression and date.fromisoformat(next_date) <= progression:
            raise ValueError("next treatment must follow progression")
        previous_end = None
        for segment in patient["dose_history"]:
            begin, end = date.fromisoformat(segment["start"]), date.fromisoformat(segment["end"])
            if begin > end or (start and begin < start) or (progression and end > progression):
                raise ValueError("invalid dose segment chronology")
            if previous_end is not None and begin <= previous_end:
                raise ValueError("overlapping or unsorted dose segments")
            previous_end = end
        for segment in patient["dose_interruptions"]:
            begin, end = date.fromisoformat(segment["start"]), date.fromisoformat(segment["end"])
            if begin > end or (start and begin < start) or (progression and end > progression):
                raise ValueError("invalid interruption chronology")
        all_segments = sorted(patient["dose_history"] + patient["dose_interruptions"], key=lambda s: s["start"])
        if any(a["end"] >= b["start"] for a,b in zip(all_segments,all_segments[1:])):
            raise ValueError("dose/interruption segments overlap")


def _assay_evaluable(sample: dict) -> bool:
    assay = sample["assay"]
    return (assay["name"] == "Guardant Infinity"
            and all(assay[x] is True for x in
                    ("rule_approved", "coverage_adequate", "sensitivity_adequate", "qc_pass"))
            and all(assay[x] for x in ("version", "amplification_rule_id", "rule_evidence",
                                       "coverage_evidence", "sensitivity_evidence", "qc_evidence")))


def _select_baseline_only(patient: dict) -> dict | None:
    """Confirm baseline independently of progression-only eligibility failures.

    This is needed for the sensitivity risk-set exclusion, not to rescue a
    primary pair whose progression identity or timing is unresolved.
    """
    if patient["start_date"] is None or patient["timing_reviewed"] is not True:
        return None
    candidates = [s for s in patient["samples"] if s["role"] == "baseline"]
    if any(s["date"] is None or s["pair_link_verified"] is None for s in candidates):
        return None
    unique = {}
    for sample in candidates:
        # A contradictory row sharing this baseline specimen ID invalidates it,
        # even when that contradictory row has a different timepoint role.
        if any(other["sample_id"] == sample["sample_id"] and _canonical(other) != _canonical(sample)
               for other in patient["samples"]):
            return None
        unique[sample["sample_id"]] = sample
    eligible = [s for s in unique.values() if s["date"] < patient["start_date"]
                and s["pair_link_verified"] is True]
    if not eligible:
        return None
    latest = max(s["date"] for s in eligible)
    selected = [s for s in eligible if s["date"] == latest]
    return selected[0] if len(selected) == 1 else None


def _select_samples(patient: dict) -> tuple[dict | None, dict | None, str | None, int]:
    """Select using timing/link metadata only, never amplification calls."""
    if patient["start_date"] is None or patient["progression_date"] is None:
        return None, None, "missing_timing", 0
    unique = {}
    duplicate_rows = 0
    for sample in patient["samples"]:
        identity = sample["sample_id"]
        if identity in unique:
            if _canonical(unique[identity]) != _canonical(sample):
                return None, None, "conflicting_sample_identity", duplicate_rows
            duplicate_rows += 1
        else:
            unique[identity] = sample
    selected = []
    for role, latest in (("baseline", True), ("progression", False)):
        candidates = [s for s in unique.values() if s["role"] == role]
        partial_baseline = selected[0] if selected else None
        if any(s["date"] is None for s in candidates):
            return partial_baseline, None, "unknown_sample_timing", duplicate_rows
        if any(s["pair_link_verified"] is None or (role == "progression" and s["eot_link_verified"] is None)
               for s in candidates):
            return partial_baseline, None, "unknown_sample_linkage", duplicate_rows
        if role == "baseline":
            samples = [s for s in candidates if s["date"] < patient["start_date"] and s["pair_link_verified"] is True]
        else:
            samples = [s for s in candidates if s["date"] >= patient["progression_date"]
                       and (patient["next_treatment_date"] is None or s["date"] < patient["next_treatment_date"])
                       and s["pair_link_verified"] is True and s["eot_link_verified"] is True]
        if not samples:
            selected.append(None)
            continue
        target = (max if latest else min)(s["date"] for s in samples)
        winners = [s for s in samples if s["date"] == target]
        if len(winners) != 1:
            return partial_baseline, None, "ambiguous_timepoint_tie", duplicate_rows
        selected.append(winners[0])
    return selected[0], selected[1], None, duplicate_rows


def _classify(patient: dict) -> dict:
    selected_baseline = _select_baseline_only(patient)
    selected_baseline_positive = bool(selected_baseline
        and _assay_evaluable(selected_baseline) and selected_baseline["assay"]["call"] == "positive")
    result = {"participant_id": patient["participant_id"], "selected_sample_ids": [],
              "duplicate_sample_rows": 0,
              "selected_baseline_positive_confirmed": selected_baseline_positive,
              "baseline_positive_call_present": any(s["role"] == "baseline" and s["assay"]["call"] == "positive"
                                                    for s in patient["samples"])}

    def finish(category: str, reasons: list[str]) -> dict:
        return dict(result, category=category, reasons=reasons)

    exclusions, unknowns = [], []
    for field, expected in (("source_doi", DOI), ("cohort", "160-300"),
                            ("histology", "PDAC"), ("treatment", "daraxonrasib")):
        value = patient[field]
        if value == "unknown":
            unknowns.append(field)
        elif value != expected:
            exclusions.append(field)
    for field in ("metastatic", "ras_mutant", "monotherapy", "progression_confirmed",
                  "baseline_somatic_detected", "response_criterion_met", "pfs_over_three_months"):
        if patient[field] is None:
            unknowns.append(field)
        elif patient[field] is not True:
            exclusions.append(field)
    for field in ("identity_verified", "independence_verified", "overlap_reviewed",
                  "prior_exposure_reviewed", "timing_reviewed", "dose_history_complete"):
        if patient[field] is not True:
            unknowns.append(field)
    if patient["line_of_therapy"] is None:
        unknowns.append("line_of_therapy")
    elif patient["line_of_therapy"] < 2:
        exclusions.append("line_of_therapy")
    if patient["start_date"] is None or patient["progression_date"] is None:
        unknowns.append("timing")
    if patient["next_treatment_status"] == "unknown":
        unknowns.append("next_treatment_status")
    if patient["prior_exposures"] is None:
        unknowns.append("prior_exposures")
    if not patient["dose_history"] or any(s["mg"] is None for s in patient["dose_history"]):
        unknowns.append("dose_history")
    if any(s["mg"] is not None and not 160 <= s["mg"] <= 300
           for s in patient["dose_history"]):
        exclusions.append("dose_outside_160_300")
    segments = sorted(patient["dose_history"] + patient["dose_interruptions"], key=lambda s:s["start"])
    if (not segments or segments[0]["start"] != patient["start_date"]
            or segments[-1]["end"] != patient["progression_date"]
            or any(date.fromisoformat(a["end"]) + timedelta(days=1) != date.fromisoformat(b["start"])
                   for a,b in zip(segments, segments[1:]))):
        unknowns.append("dose_history_undocumented_gap")
    if exclusions:
        return finish("excluded", sorted(set(exclusions + unknowns)))
    if unknowns:
        return finish("eligibility_unknown", sorted(set(unknowns)))
    baseline, progression, problem, duplicates = _select_samples(patient)
    result["duplicate_sample_rows"] = duplicates
    if problem:
        return finish("eligibility_unknown", [problem])
    result["selected_sample_ids"] = [s["sample_id"] for s in (baseline, progression) if s]
    if baseline is None or not _assay_evaluable(baseline) or baseline["assay"]["call"] not in ("positive", "negative"):
        return finish("eligibility_unknown", ["baseline_amplification_evaluability"])
    if baseline["assay"]["call"] == "positive":
        return finish("baseline_positive", ["baseline_assay_reported_amplification"])
    if patient["amplification_comparability_verified"] is not True:
        return finish("outcome_unknown", ["pair_amplification_comparability"])
    if patient["postprogression_exposure_unchanged_verified"] is not True:
        return finish("outcome_unknown", ["postprogression_exposure_until_eot"])
    if progression is None or not _assay_evaluable(progression) or progression["assay"]["call"] not in ("positive", "negative"):
        return finish("outcome_unknown", ["progression_amplification_evaluability"])
    return finish("evaluable_positive" if progression["assay"]["call"] == "positive"
                  else "evaluable_negative", [])


def summarize(document: dict) -> dict:
    """Process invented fixtures; patient acquisition and execution are disabled."""
    validate_document(document)
    grouped = {}
    duplicate_rows = 0
    for patient in document["patients"]:
        key = patient["participant_id"]
        entries = grouped.setdefault(key, {})
        fingerprint = _canonical(patient)
        if fingerprint in entries:
            duplicate_rows += 1
        entries[fingerprint] = patient
    # Independently supplied aliases may reveal one donor under several IDs.
    alias_owners = {}
    for key, entries in grouped.items():
        for patient in entries.values():
            for alias in [key, *patient["identity_aliases"]]:
                alias_owners.setdefault(alias, set()).add(key)
    collision_ids = set().union(*(owners for owners in alias_owners.values() if len(owners) > 1)) if alias_owners else set()
    sample_owners = {}
    for key, entries in grouped.items():
        for patient in entries.values():
            for sample in patient["samples"]:
                sample_owners.setdefault(sample["sample_id"], set()).add(key)
    for owners in sample_owners.values():
        if len(owners) > 1:
            collision_ids.update(owners)
    records = []
    for key in sorted(grouped):
        entries = grouped[key]
        if len(entries) != 1 or key in collision_ids:
            records.append({"participant_id": key, "category": "eligibility_unknown",
                            "reasons": ["conflicting_or_overlapping_participant_identity"],
                            "selected_sample_ids": [], "duplicate_sample_rows": 0,
                            "selected_baseline_positive_confirmed": False,
                            "baseline_positive_call_present": any(s["role"] == "baseline" and s["assay"]["call"] == "positive"
                                for p in entries.values() for s in p["samples"])})
        else:
            records.append(_classify(next(iter(entries.values()))))
    flow = {name: 0 for name in ("excluded", "eligibility_unknown", "baseline_positive",
                                 "outcome_unknown", "evaluable_positive", "evaluable_negative")}
    flow.update(Counter(row["category"] for row in records))
    k = flow["evaluable_positive"]
    n = k + flow["evaluable_negative"]
    u = flow["outcome_unknown"]
    e = sum(r["category"] == "eligibility_unknown" and not r["selected_baseline_positive_confirmed"]
            for r in records)
    identity_certified = not collision_ids and all(len(entries) == 1 and all(
        p[field] is True for p in entries.values()
        for field in ("identity_verified", "independence_verified", "overlap_reviewed"))
        for entries in grouped.values())
    if n + u + e > 500:
        raise ValueError("synthetic planning envelope exceeded")
    return {"data_class": "synthetic", "patient_execution_enabled": False,
            "input_rows": len(document["patients"]), "unique_identity_labels": len(grouped),
            "duplicate_patient_rows_removed": duplicate_rows, "participant_flow": flow,
            "numerator": k, "denominator": n, "denominator_certified": bool(identity_certified),
            "count_status": "synthetic_independent_participants" if identity_certified else "provisional_identity_labels_only",
            "proportion": k/n if n and identity_certified else None,
            "exact_95_interval": exact_binomial(k, n) if identity_certified else [None, None],
            "baseline_positive_calls_seen": sum(r["baseline_positive_call_present"] for r in records),
            "selected_baseline_positives_confirmed": sum(r["selected_baseline_positive_confirmed"] for r in records),
            "eligibility_unknown_potential_risk_set": e,
            "missing_outcome_bounds": [k/(n+u), (k+u)/(n+u)] if n+u and identity_certified else [None, None],
            "missing_outcome_completion_intervals": [exact_binomial(k,n+u), exact_binomial(k+u,n+u)] if identity_certified else None,
            "eligibility_and_outcome_bounds": [k/(n+u+e), (k+u+e)/(n+u+e)] if n+u+e and identity_certified else [None, None],
            "eligibility_and_outcome_completion_intervals": [exact_binomial(k,n+u+e), exact_binomial(k+u+e,n+u+e)] if identity_certified else None,
            "bounds_caveat": "Logical extreme-completion bounds, not confidence intervals. Primary estimates and all bounds withheld if independent identity cannot be certified; counts then describe provisional labels only.",
            "records": records}


def run_patient_analysis(*args, **kwargs):
    raise PermissionError("PCR-006 patient-data acquisition and numerical execution remain disabled")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", help="run bundled invented fixture only")
    args = parser.parse_args(argv)
    if not args.synthetic:
        parser.error("patient execution disabled; only --synthetic is implemented")
    raw = (HERE / "synthetic-fixtures.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SYNTHETIC_SHA256:
        raise ValueError("bundled synthetic fixture digest mismatch")
    print(json.dumps(summarize(json.loads(raw)), indent=2, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
