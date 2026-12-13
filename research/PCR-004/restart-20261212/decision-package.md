# PCR-004 decision package: proposed, not locked or approved

**Proposed priority:** reproduce Jaaks' published pancreatic classification
agreement between original and validation screens, conditional on the selected
follow-up panel. Keep PANC-1 supplied-score duplicate agreement as a separate
candidate. Neither protocol is preregistered, approved for outcome access,
installed in the worker, or ready for numerical dispatch. No novelty or biological
result is claimed.

Source qualification is recorded in [Jaaks eligibility](jaaks-eligibility.md) and
[PANC-1 eligibility](panc1-eligibility.md), with the latter's
[metadata receipt](panc1-metadata.json). Their unresolved premises remain part of
this proposal. This package does not replace the existing Driehuis estimand.

## Proposed Jaaks reproduction

**Question.** Can the publication's pancreatic original-versus-validation synergy
classification comparison be reproduced from the identified deposited records,
using its original eligibility and aggregation rules?

**Unit and scope.** One publication-defined combination–cell-line pair present
in both screens after documented exclusions. Retain model, compound, anchor/library
orientation, concentration and screen identities until the original aggregation
is reconstructed. Do not assume swapped orientations are interchangeable or
multiply the reported 59 combinations and 29 pancreatic lines into an eligible
sample size. The intended target is the published pancreatic panel; a PDAC-only
subset would be a changed question unless histology and a separate endpoint are
reviewed. Distinct cell lines are contexts, not repeated measurements of one
condition.

**Primary endpoint.** Reproduce the pancreatic F-score reported in Extended Data
Fig.3e, with the original screen as the reference classification. This is agreement
with a reference screen, not biological ground truth. Secondary audit outputs
would be the exact TP/FP/TN/FN counts and the corresponding recall and precision.
Methods, *Reproducibility* (PDF p10), confirms the original screen as the
reference. TP means positive in both, FP means validation-positive/original-negative, and FN
means validation-negative/original-positive. An undefined denominator is reported
as undefined, never silently set to zero.

**Classification and aggregation.** The source rule requires combination
IC50 below twice the maximum screened library concentration and either log2
potency shift at least 3 or efficacy shift at least 0.2. At least half of replicate
measurements must qualify; either anchor concentration can establish the pair's
call. Methods *Classifying synergy* and *Reproducibility*, plus Extended Data
Fig.3e, must be reconciled with the actual deposit fields. In particular, whether
the reported comparison uses supplied classes, replicate voting or thresholded
screen-level aggregates must be documented. Averaging scores before thresholding
cannot silently replace voting on individual classifications. No new fit,
normalization, dose choice, synergy model or optimal threshold is proposed.

**Controls and dependence.** Retain original and validation screen labels and
matched model/condition identities. The original screen is a reference, not a
positive-control treatment. Before a scientific run, fixture controls must cover
identical and entirely discordant calls, threshold equalities, the strict IC50
eligibility boundary, half-vote ties, both anchor levels, missing counterparts,
conflicting duplicates and zero denominators. A supplied-score comparison need
not refit raw wells; it cannot validate upstream normalization. Shared plate
controls or fit parameters prevent an automatic assumption that all rows are
independent. No inferential uncertainty estimate or independence claim is proposed
until the dependency unit is qualified.

**Proposed exclusions.** Apply the authors' documented QC and eligibility for the
specific published target; report their application separately from new parser
failures. Fail closed on unresolved identities, orientation/dose incompatibility,
missing screen pairs, duplicated exports posing as repeats, nonfinite required
scores, ambiguous aggregation or unknown screening/QC status. Do not drop a
matched pair because its classifications disagree. Retain a complete disposition
manifest rather than repair or impute failures. No best-pair or best-cell-line
selection is allowed. The analysis remains conditional on the authors' follow-up
selection and cannot estimate agreement for unselected combinations.

**Proposed tolerance.** Pair membership, class labels and confusion counts must
agree exactly between implementations. Preserve published inclusive/strict
boundaries; do not add a numerical tolerance that changes a class. For derived
ratios from identical integer counts, use absolute arithmetic agreement within
`1e-12`. Comparison with a rounded published target would use its documented
rounding interval, not an invented scientific equivalence margin. The exact
publication precision and rounding rule remain to be supplied before locking.

**Independent check.** After input access is approved, two independently written
readers should agree on source identities, permitted input hashes, pairing,
exclusions and counts. A separate implementation should calculate the endpoint
directly from the agreed contingency counts and check the locked published target.
Fixtures and verifier review must precede scientific execution. This package
contains no verifier code and reports no tests or outcome calculation.

## Separate PANC-1 candidate

**Question and unit.** Within the original activity-selected PANC-1 training
panel, how often do two genuine, separately labelled supplied gamma measurements
for the same compound pair yield the same class? The unit is the paired condition
in this one assay; the two records must not be duplicated exports. Do not infer
that directories `9191` and `9197` are the two repeats, or use a training mean as
two measurements. This is descriptive technical repeatability, not independent
biological or cross-laboratory reproduction.

**Proposed endpoint.** Primary: number of discordant complete eligible pairs
divided by the number of complete eligible pairs. Report the full 2×2 table and
both directional discordance counts as descriptive checks. Use gamma `<0.95`
for synergy and gamma `≥0.95` for non-synergy: the equality boundary is explicit
in [Pourmousa et al., Fig.3b](https://doi.org/10.1038/s41467-025-56818-6), unlike
less precise narrative wording. Do not tune this threshold, select another metric,
or classify the average and call that repeat agreement. Gamma was selected after
comparing stability on these same duplicates; this panel cannot independently
establish its superiority.

**Controls, exclusions, tolerance and verification.** Future fixtures should
include values just below, exactly on and just above 0.95; matched identical and
discordant pairs; reversed compound identifiers; duplicated exports; missing and
nonfinite values. Canonicalisation must follow a documented compound/assay map,
not names alone. Exclude or stop on unresolved repeat roles, partial pairs,
conflicting duplicates, wrong panel membership and unavailable required fields;
record all exclusions without selecting for synergy. Require exact classification
and count agreement and the same `1e-12` arithmetic check for a ratio. Two independent
readers must agree on pair identities and counts. No confidence interval treating
all pairs as independent is proposed while shared-control and compound dependencies
are unresolved. Raw wells are not required for this supplied-score description;
recalculating gamma would require a separate method, normalization and control audit.

The published duplicate gamma correlation **0.83** is a continuous-score benchmark,
not a classification-agreement target or a prediction of the disagreement fraction.
Reproducing that correlation would be a separate published-result check requiring
its exact input and rounding convention. Neither candidate will pool PANC-1 gamma
labels with Jaaks Bliss-shift classifications.

## Missing evidence and the single future scientific decision

| Required item before locking | Current status / smallest resolving evidence |
|---|---|
| Jaaks exact original/validation pair and aggregate schema | Custodian metadata identifies fitted files, raw ZIPs and Day-1 files, but bodies remain unopened. Obtain an outcome-masked dictionary/provenance extract showing screen, model, condition, role/dose, aggregation and QC keys. Determine whether published classes or adequate component scores are supplied. |
| Jaaks numerical reproduction target | The publication identifies Fig.3e and its metric, but the exact pancreas target, denominator/exclusions and displayed precision have not been independently transcribed/qualified. Outcome-bearing source-data/figure-workbook acquisition is outside the current read boundary. A separately permitted, exact target locator/value and rounding convention are required; cross-tissue ranges are not a pancreatic target. |
| PANC-1 pair-level input | Identify a versioned file/member with both unaveraged repeat scores, training-panel membership and a provenance map. Inventory names, the training mean and 0.83 cannot settle this. An outcome-masked dictionary may settle roles before any score is seen. |
| Scope of permitted use | Record exact input/member/version and applicable grant for local analysis, retention and reporting. Jaaks' specific deposit restrictions/null API licence fields and PANC-1's distinct archive/code/article grants remain as documented; no unrestricted dataset permission is assumed and no licence decision is made here. |
| Final method identity | Resolve publication-to-field aggregation, reference direction, boundary handling, eligibility and target precision; then freeze all fields above in a separate reviewed protocol. |
| Independent verifier | Prepare and independently test the chosen parser/calculator using synthetic fixtures. Fixture success would qualify the verifier, not prove a scientific result or release an operational pause. |

**Future consolidated decision requested only when these inputs are concrete:**
authorise the exact Jaaks published-result reproduction, including its scoped
input use, frozen pairing/aggregation/exclusion rules, numerical target and reviewed
verifier. PANC-1 remains a separately named optional protocol; it must receive its
own method/input disposition if advanced. The present proposal is not that approval
and does not ask the owner to approve missing evidence.

Allowed next work is outcome-masked documentation qualification and protocol/
fixture preparation under the standing mandate. No scientific run, outcome-file
retrieval, queue submission, worker activation, licence change, contact or external
publication follows from this document. Existing operational and scientific gates
continue to apply independently.

AlphaFold Kinome remains a later computational-resource candidate only, as recorded
in the Jaaks note; no retrieval or run is proposed here. PCR-001–003 and PCR-005
retain their existing questions, exclusions, evidence and gates. The completed
Lean reproduction and single archived LockedDesign run remain unchanged.

Independent review of this package rechecked the primary Methods on 12 December,
confirmed the comparison direction and classification boundaries, and retained the
unresolved publication-to-field aggregation and exact pancreatic target.
