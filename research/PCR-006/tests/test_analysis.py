from copy import deepcopy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import analysis
from fixture_factory import document, fixture_document, patient


def test_fixture_pin_and_factory_agree():
    raw = (ROOT / "synthetic-fixtures.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == analysis.SYNTHETIC_SHA256
    assert json.loads(raw) == fixture_document()


def test_all_fixture_outcomes_and_selection():
    result = analysis.summarize(fixture_document())
    assert result["participant_flow"] == {"excluded": 1, "eligibility_unknown": 3,
        "baseline_positive": 1, "outcome_unknown": 2, "evaluable_positive": 2,
        "evaluable_negative": 3}
    assert (result["numerator"], result["denominator"]) == (2, 5)
    assert result["duplicate_patient_rows_removed"] == 1
    assert result["missing_outcome_bounds"] == [2/7, 4/7]
    records = {r["participant_id"]: r for r in result["records"]}
    assert records["SYN-P009"]["selected_sample_ids"] == ["SYN-P009-B", "SYN-P009-E"]
    assert records["SYN-P010"]["reasons"] == ["ambiguous_timepoint_tie"]
    assert records["SYN-P011"]["duplicate_sample_rows"] == 1


@pytest.mark.parametrize("k,n,expected", [
    (0,0,[None,None]), (0,1,[0,.975]), (1,1,[.025,1]),
    (0,10,[0,1-.025**.1]), (10,10,[.025**.1,1]),
    (5,10,[.18708602844739855,.8129139715526015])])
def test_known_exact_intervals(k,n,expected):
    actual=analysis.exact_binomial(k,n)
    assert actual == expected if n == 0 else actual == pytest.approx(expected, abs=2e-14)


@pytest.mark.parametrize("k,n", [(-1,10),(11,10),(1,-1),(True,2),(1.0,2),(0,501)])
def test_bad_binomial_counts(k,n):
    with pytest.raises(ValueError): analysis.exact_binomial(k,n)


@pytest.mark.parametrize("field,value", [
    ("histology","other"),("treatment","other"),("monotherapy",False),
    ("ras_mutant",False),("metastatic",False),("line_of_therapy",1),
    ("pfs_over_three_months",False),("response_criterion_met",False),("baseline_somatic_detected",False),
    ("progression_confirmed",False),("source_doi","wrong-publication")])
def test_prespecified_exclusions(field,value):
    p=patient(); p[field]=value
    assert analysis.summarize(document([p]))["participant_flow"]["excluded"] == 1


@pytest.mark.parametrize("field", ["identity_verified","independence_verified","overlap_reviewed",
    "histology","line_of_therapy","prior_exposures","prior_exposure_reviewed",
    "timing_reviewed","dose_history_complete","pfs_over_three_months","baseline_somatic_detected"])
def test_eligibility_unknown_is_not_negative(field):
    p=patient(); p[field]="unknown" if field=="histology" else None
    r=analysis.summarize(document([p]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["denominator"]==0


@pytest.mark.parametrize("field", ["version","amplification_rule_id","rule_evidence","coverage_evidence",
    "sensitivity_evidence","qc_evidence","rule_approved","coverage_adequate","sensitivity_adequate","qc_pass"])
def test_amplification_specific_evidence_both_timepoints(field):
    for timepoint,category in ((0,"eligibility_unknown"),(1,"outcome_unknown")):
        p=patient();p["samples"][timepoint]["assay"][field]=None
        r=analysis.summarize(document([p]))
        assert r["participant_flow"][category]==1
        assert r["denominator"]==0


def test_version_change_needs_comparability():
    p=patient();p["samples"][1]["assay"]["version"]="SYN-version-2"
    p["amplification_comparability_verified"]=None
    assert analysis.summarize(document([p]))["participant_flow"]["outcome_unknown"]==1


def test_conflicting_duplicate_and_alias_overlap_withhold():
    p=patient();q=deepcopy(p);q["samples"][1]["assay"]["call"]="positive"
    r=analysis.summarize(document([p,q]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["denominator"]==0


@pytest.mark.parametrize("kind", ["primary_id_alias", "sample_id"])
def test_global_identity_contradictions_withhold_all_affected(kind):
    p,q=patient(1),patient(2)
    if kind == "primary_id_alias":q["identity_aliases"]=[p["participant_id"]]
    else:q["samples"][1]["sample_id"]=p["samples"][1]["sample_id"]
    result=analysis.summarize(document([p,q]))
    assert result["participant_flow"]["eligibility_unknown"]==2
    assert result["denominator"]==0
    assert result["denominator_certified"] is False
    assert result["eligibility_and_outcome_bounds"]==[None,None]


def test_uncertain_identity_withholds_primary_estimate_even_with_positive_control():
    p,q=patient(1),patient(2);p["samples"][1]["assay"]["call"]="positive"
    q["overlap_reviewed"]=None
    result=analysis.summarize(document([p,q]))
    assert result["numerator"]==1 and result["denominator"]==1
    assert result["denominator_certified"] is False
    assert result["proportion"] is None
    assert result["exact_95_interval"]==[None,None]


def test_baseline_positive_call_retained_when_other_eligibility_unknown():
    p=patient();p["histology"]="unknown";p["samples"][0]["assay"]["call"]="positive"
    r=analysis.summarize(document([p]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["baseline_positive_calls_seen"]==1
    assert r["records"][0]["baseline_positive_call_present"] is True


def test_baseline_positive_unknown_eligibility_excluded_from_outer_risk_set():
    p,q=patient(1),patient(2)
    p["samples"][1]["assay"]["call"]="positive"
    q["histology"]="unknown";q["samples"][0]["assay"]["call"]="positive"
    result=analysis.summarize(document([p,q]))
    assert result["participant_flow"]["eligibility_unknown"]==1
    assert result["selected_baseline_positives_confirmed"]==1
    assert result["eligibility_unknown_potential_risk_set"]==0
    assert result["eligibility_and_outcome_bounds"]==[1,1]


@pytest.mark.parametrize("timing_reviewed", [None,False])
def test_unreviewed_baseline_timing_cannot_remove_unknown_from_risk_set(timing_reviewed):
    p,q=patient(1),patient(2)
    p["samples"][1]["assay"]["call"]="positive"
    q["histology"]="unknown";q["timing_reviewed"]=timing_reviewed
    q["samples"][0]["assay"]["call"]="positive"
    r=analysis.summarize(document([p,q]))
    assert r["baseline_positive_calls_seen"]==1
    assert r["selected_baseline_positives_confirmed"]==0
    assert r["eligibility_unknown_potential_risk_set"]==1
    assert r["eligibility_and_outcome_bounds"]==[.5,1]


def test_known_baseline_positive_excluded_when_progression_selection_ambiguous():
    p,q=patient(1),patient(2)
    p["samples"][1]["assay"]["call"]="positive"
    q["samples"][0]["assay"]["call"]="positive"
    tied=deepcopy(q["samples"][1]);tied["sample_id"]="SYN-progression-tie";q["samples"].append(tied)
    r=analysis.summarize(document([p,q]))
    assert r["selected_baseline_positives_confirmed"]==1
    assert r["eligibility_unknown_potential_risk_set"]==0
    assert r["eligibility_and_outcome_bounds"]==[1,1]


@pytest.mark.parametrize("problem", ["conflicting_progression", "unknown_progression_date"])
def test_baseline_confirmation_independent_of_progression_only_problem(problem):
    p,q=patient(1),patient(2)
    p["samples"][1]["assay"]["call"]="positive"
    q["samples"][0]["assay"]["call"]="positive"
    if problem == "conflicting_progression":
        extra=deepcopy(q["samples"][1]);extra["assay"]["call"]="positive";q["samples"].append(extra)
    else:q["progression_date"]=None
    r=analysis.summarize(document([p,q]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["selected_baseline_positives_confirmed"]==1
    assert r["eligibility_unknown_potential_risk_set"]==0
    assert r["eligibility_and_outcome_bounds"]==[1,1]


def test_unknown_linkage_repeat_cannot_be_dropped():
    p=patient();s=deepcopy(p["samples"][0]);s.update(sample_id="SYN-repeat",pair_link_verified=None)
    p["samples"].append(s)
    r=analysis.summarize(document([p]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["records"][0]["reasons"]==["unknown_sample_linkage"]


def test_missing_repeat_date_cannot_be_dropped():
    p=patient();s=deepcopy(p["samples"][0]);s.update(sample_id="SYN-repeat",date=None)
    p["samples"].append(s)
    r=analysis.summarize(document([p]))
    assert r["participant_flow"]["eligibility_unknown"]==1
    assert r["records"][0]["reasons"]==["unknown_sample_timing"]


@pytest.mark.parametrize("value", [None,False])
def test_postprogression_exposure_needs_attestation(value):
    p=patient();p["postprogression_exposure_unchanged_verified"]=value
    assert analysis.summarize(document([p]))["participant_flow"]["outcome_unknown"]==1


@pytest.mark.parametrize("field", ["start_date","progression_date"])
def test_unknown_timing_is_not_malformed(field):
    p=patient();p[field]=None
    assert analysis.summarize(document([p]))["participant_flow"]["eligibility_unknown"]==1


def test_dose_gap_needs_documented_interruption():
    p=patient();p["dose_history"][0]["end"]="2025-03-01"
    p["dose_history"].append({"start":"2025-03-10","end":"2025-06-01","mg":160})
    assert analysis.summarize(document([p]))["participant_flow"]["eligibility_unknown"]==1
    p["dose_interruptions"]=[{"start":"2025-03-02","end":"2025-03-09","evidence":"SYN-interruption-source"}]
    assert analysis.summarize(document([p]))["denominator"]==1
    q=patient(2);q["identity_aliases"]=p["identity_aliases"]
    r=analysis.summarize(document([p,q]))
    assert r["participant_flow"]["eligibility_unknown"]==2
    assert r["denominator"]==0


def test_conflicting_sample_id_and_missing_pairs():
    p=patient(); q=deepcopy(p["samples"][1]);q["assay"]["call"]="positive";p["samples"].append(q)
    assert analysis.summarize(document([p]))["participant_flow"]["eligibility_unknown"]==1
    p=patient();p["samples"]=p["samples"][:1]
    assert analysis.summarize(document([p]))["participant_flow"]["outcome_unknown"]==1


def test_outcome_does_not_drive_sample_selection():
    p=patient();q=deepcopy(p["samples"][1]);q.update(sample_id="SYN-late",date="2025-06-03")
    p["samples"].append(q)
    first=analysis.summarize(document([p]))["records"][0]["selected_sample_ids"]
    for s in p["samples"]:s["assay"]["call"]="positive"
    second=analysis.summarize(document([p]))["records"][0]["selected_sample_ids"]
    assert first==second


def test_next_treatment_excludes_late_sample_and_unknown_is_retained():
    p=patient();p["next_treatment_status"]="date_known";p["next_treatment_date"]="2025-06-02"
    assert analysis.summarize(document([p]))["participant_flow"]["outcome_unknown"]==1
    p["next_treatment_status"]="unknown";p["next_treatment_date"]=None
    assert analysis.summarize(document([p]))["participant_flow"]["eligibility_unknown"]==1


@pytest.mark.parametrize("mutate", [
    lambda d:d.update(data_class="clinical"), lambda d:d.update(extra=1),
    lambda d:d.update(schema_version=True),
    lambda d:d["patients"][0].update(participant_id="real-patient"),
    lambda d:d["patients"][0]["dose_history"][0].update(mg=float("nan")),
    lambda d:d["patients"][0].update(line_of_therapy=True),
    lambda d:d["patients"][0].update(line_of_therapy=2.0),
    lambda d:d["patients"][0].update(start_date="2025-02-30"),
    lambda d:d["patients"][0].update(progression_date="2024-01-01"),
    lambda d:d["patients"][0]["samples"][0]["assay"].update(call="probably"),
    lambda d:d["patients"][0]["dose_history"][0].update(mg=True),
    lambda d:d["patients"][0]["dose_history"].append(dict(d["patients"][0]["dose_history"][0])),
])
def test_malformed_documents_fail_closed(mutate):
    d=document([patient()]);mutate(d)
    with pytest.raises((ValueError,jsonschema.ValidationError)):analysis.summarize(d)


def test_execution_gate_and_no_input_path():
    with pytest.raises(PermissionError):analysis.run_patient_analysis("anything")
    for args in ([],["--input","clinical.csv"],["--enable"],["--synthetic","clinical.csv"]):
        p=subprocess.run([sys.executable,"-B",str(ROOT/"analysis.py"),*args],capture_output=True)
        assert p.returncode!=0
    p=subprocess.run([sys.executable,"-B",str(ROOT/"analysis.py"),"--synthetic"],capture_output=True)
    assert p.returncode==0
    assert json.loads(p.stdout)["patient_execution_enabled"] is False


def test_empty_and_order_invariance():
    assert analysis.summarize(document([]))["exact_95_interval"]==[None,None]
    d=fixture_document();expected=analysis.summarize(d)
    d["patients"].reverse()
    for p in d["patients"]:p["samples"].reverse()
    assert analysis.summarize(d)==expected
