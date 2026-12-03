"""Invented software controls. No source-derived patient values or randomness."""
from copy import deepcopy


def patient(number=1):
    key = f"SYN-P{number:03d}"
    assay = {"name": "Guardant Infinity", "version": "SYN-version-1",
             "amplification_rule_id": "SYN-rule-1", "rule_approved": True,
             "rule_evidence": "SYN-rule-evidence", "coverage_adequate": True,
             "coverage_evidence": "SYN-coverage-evidence", "sensitivity_adequate": True,
             "sensitivity_evidence": "SYN-sensitivity-evidence", "qc_pass": True,
             "qc_evidence": "SYN-qc-evidence", "call": "negative"}
    base = {"sample_id": f"{key}-B", "role": "baseline", "date": "2025-01-01",
            "pair_link_verified": True, "eot_link_verified": False,
            "source_refs": ["SYN-pair-receipt"], "assay": deepcopy(assay)}
    end = {"sample_id": f"{key}-E", "role": "progression", "date": "2025-06-02",
           "pair_link_verified": True, "eot_link_verified": True,
           "source_refs": ["SYN-pair-receipt"], "assay": deepcopy(assay)}
    return {"participant_id": key, "identity_aliases": [key+"-alias"],
            "source_doi": "10.1038/s41591-026-04537-w", "cohort": "160-300",
            "identity_verified": True, "independence_verified": True, "overlap_reviewed": True,
            "histology": "PDAC", "metastatic": True, "ras_mutant": True,
            "line_of_therapy": 2, "prior_exposures": ["SYN-prior-regimen"],
            "prior_exposure_reviewed": True, "treatment": "daraxonrasib", "monotherapy": True,
            "response_criterion_met": True, "pfs_over_three_months": True, "progression_confirmed": True,
            "baseline_somatic_detected": True, "start_date": "2025-01-02",
            "progression_date": "2025-06-01", "next_treatment_status": "none",
            "next_treatment_date": None, "timing_reviewed": True,
            "dose_history_complete": True, "dose_interruptions": [],
            "dose_history": [{"start": "2025-01-02", "end": "2025-06-01", "mg": 200}],
            "amplification_comparability_verified": True,
            "postprogression_exposure_unchanged_verified": True,
            "source_refs": ["SYN-identity-overlap-histology-exposure-timing-review"],
            "samples": [base, end]}


def document(patients):
    return {"schema_version": 1, "data_class": "synthetic", "patients": patients}


def fixture_document():
    rows = [patient(i) for i in range(1, 13)]
    rows[0]["samples"][1]["assay"]["call"] = "positive"
    rows[2]["samples"][1]["assay"]["call"] = "failure"
    rows[2]["samples"][1]["assay"]["qc_pass"] = False
    rows[3]["samples"][0]["assay"]["sensitivity_evidence"] = None
    rows[4]["samples"][0]["assay"]["call"] = "positive"
    rows[5]["dose_history"] = [
        {"start": "2025-01-02", "end": "2025-03-01", "mg": 300},
        {"start": "2025-03-02", "end": "2025-06-01", "mg": 160}]
    rows[5]["samples"][1]["assay"]["call"] = "positive"
    rows[6]["cohort"] = "lower-dose"
    rows[6]["dose_history"][0]["mg"] = 120
    rows[7]["dose_history"][0]["mg"] = None
    early = deepcopy(rows[8]["samples"][0])
    early.update(sample_id="SYN-P009-earlier", date="2024-12-01")
    early["assay"]["call"] = "positive"
    late = deepcopy(rows[8]["samples"][1])
    late.update(sample_id="SYN-P009-later", date="2025-06-03")
    late["assay"]["call"] = "positive"
    rows[8]["samples"].extend([early, late])
    tied = deepcopy(rows[9]["samples"][0])
    tied["sample_id"] = "SYN-P010-tie"
    rows[9]["samples"].append(tied)
    rows[10]["samples"].append(deepcopy(rows[10]["samples"][1]))
    rows[11]["samples"][1]["assay"]["call"] = "unknown"
    rows.append(deepcopy(rows[1]))
    return document(rows)


if __name__ == "__main__":
    import json
    print(json.dumps(fixture_document(), sort_keys=True, indent=2))
