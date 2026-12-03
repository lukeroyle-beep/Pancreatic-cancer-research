# Eligibility contract and evidence dictionary

`eligibility.schema.json` describes invented software controls, not the unknown
source workbook columns. Its `data_class` must be `synthetic`; participant,
sample, alias and evidence identifiers carry `SYN-` prefixes. A renamed clinical
record would remain forbidden. Schema validation checks structure and chronology;
it does not verify the truth of an assertion or authorize access. A clinical
source-to-contract mapping and evidence review remain separate human gates.

| Fields | Required meaning in a later, separately approved mapping |
|---|---|
| `participant_id`, `identity_aliases`, `identity_verified`, `independence_verified`, `overlap_reviewed` | Controlled crosswalk proves one independent patient, source cohort membership and overlap across tables/related publications. Review unresolved aliases before any denominator. |
| `source_doi`, `cohort`, `histology`, `metastatic`, `ras_mutant` | Exact source cohort and independently adjudicated histology/status, not inference from a paper title. |
| `line_of_therapy`, `prior_exposures`, `prior_exposure_reviewed`, `treatment`, `monotherapy` | Source-linked regimen/prior exposure review; empty documented history differs from unknown `null`. No pooled inhibitors or inseparable combinations. |
| `response_criterion_met`, `pfs_over_three_months`, `progression_confirmed` | Custodian applies the exact published eligibility predicates. No individual response magnitudes, survival times or ambiguous month conversion enter this contract. |
| `baseline_somatic_detected` | Published shedding eligibility only; never a substitute for KRAS amplification sensitivity. |
| `start_date`, `progression_date`, `next_treatment_status/date`, `timing_reviewed` | Dates and linkage independently reviewed. Unknown dates stay unknown; impossible dates/chronology fail validation. |
| `dose_history`, `dose_interruptions`, `dose_history_complete` | Every administered dose through progression, gaps explicitly accounted for as documented interruptions, with source evidence. The prototype conservatively requires full daily segment coverage. |
| `postprogression_exposure_unchanged_verified` | Source-linked attestation that exposure/dose did not change and no new therapy intervened between progression and selected EOT draw. False/unknown is outcome unknown. |
| `source_refs` | Exact extraction receipt/row citations proving the associated metadata; synthetic tokens do not satisfy the clinical gate. |
| `samples[].sample_id`, `role`, `date`, `pair_link_verified`, `eot_link_verified` | Exact specimen identity, temporal role and clinical linkage, with globally unique specimen-to-patient mapping. EOT alone is not progression. |
| `assay.name`, `assay.version` | Name plus exact version binding. In a clinical mapping, `version` must resolve to the lab panel, wet-lab and bioinformatics/copy-number-caller revisions; a generic platform label is insufficient. |
| `amplification_rule_id`, `rule_evidence`, `rule_approved` | Frozen amplification-specific reported-call vocabulary, reportable range and version-specific interpretation, supported by evidence and human scientific approval. No threshold is supplied by this prototype. |
| `coverage_adequate/evidence`, `sensitivity_adequate/evidence` | KRAS amplification-specific coverage and validated sensitivity applicable to this exact version/specimen, including input quantity, tumour fraction/shedding and limits where relevant. An SNV detection limit cannot substitute. |
| `qc_pass/evidence`, `call` | Sample-specific QC and original call (`positive`, `negative`, `unknown`, `failure`); missing/failed calls never become negative. |
| `amplification_comparability_verified` | Independent version/specimen comparability review for the pair. Different versions need evidence and approval; identical names do not prove comparability. |

Evidence fields can be null for unknowns. Evidence strings in these fixtures do
not encode assay cutoffs and confer no scientific approval. Clinical validation
would require resolvable underlying documents and separate reviewer attestations;
booleans cannot replace that audit. Exact schema columns, missing-value encodings,
units and hidden workbook content remain unverified because those files were not
opened. A mapping must be reviewed before permitted acquisition and execution.

Duplicate identical patient rows collapse with a count; conflicting patient rows,
alias-to-ID collisions and cross-patient specimen collisions withhold independent
identity certification. Any unresolved independence suppresses primary estimates,
intervals and participant-based bounds. Flow counts then describe provisional
labels only. Per-record reasons, selected sample IDs and duplicate counts support
reconciliation. The baseline-positive observation flag includes unselected
pretreatment calls in the synthetic fixtures only; `selected_baseline_positive_confirmed` additionally requires
unambiguous baseline selection, reviewed timing and amplification evaluability.
Only the latter excludes an eligibility-unknown record from outer missingness
scenarios. This prevents an older unused positive call from changing the frozen
sample-selection rule.
