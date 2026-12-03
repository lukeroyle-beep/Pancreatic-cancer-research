# PCR-006: dormant daraxonrasib resistance protocol

**Version 0.1, 3 December 2026 — proposed, not scientifically approved.**
Preparation, public methods/metadata qualification and synthetic validation only.
Patient-data acquisition and numerical execution are disabled. This is a separate
protocol reservation, not an amendment to PCR-003 and not a registered worker job.
The protocol remains a draft until a human freezes the exact scientific plan,
input inventory, assay rules, precision justification and bounded authority.

## One primary descriptive endpoint

Among independent, baseline-negative, amplification-assay-evaluable PDAC patients
receiving daraxonrasib monotherapy who meet the published acquired-resistance
eligibility criteria, estimate the proportion with **newly detectable
assay-reported KRAS amplification at progression**. The independent unit is one
patient, represented by one prespecified pretreatment/progression pair. Baseline negativity
is relative to the selected pretreatment sample, not every historical specimen. The
question is descriptive: how often does this classification occur in that
selected evaluable cohort? There is no null-hypothesis test or efficacy hypothesis.

The source candidate is the Aronchik 2026 160–300 mg paired cohort, DOI
[10.1038/s41591-026-04537-w](https://doi.org/10.1038/s41591-026-04537-w),
trial NCT05379985. The reported 44 paired cases are a candidate ceiling, not a
verified eligible denominator. The 13 lower-dose pairs are excluded. Do not pool
adagrasib, sotorasib, preclinical models or other publications. GSE335219 is
preclinical and supplies no clinical denominator.

The paper's baseline detectable-somatic-variant criterion is not proof of
amplification-specific baseline sensitivity. Requiring baseline negativity and
independently documented amplification evaluability at both timepoints makes
this a **proposed stricter reanalysis**. It is not a reproduction of the paper's
published amplification classification unless a human reviewer demonstrates
rule-level equivalence, including the publication's known/likely-oncogenic
OncoKB annotation criterion. Whether an assay-reported amplification call maps
to that annotation is unresolved and requires scientific adjudication.
A reported copy-number call does not establish which
allele is amplified. A negative call means not detected under the documented
assay, not biological absence. Neither the endpoint nor temporal ordering proves
causality, mechanism, clinical benefit or therapeutic efficacy.

## Preregistered selection and exclusions

These are proposed rules to freeze before any permitted outcome extraction.
No progression amplification call may influence pair selection, rule design or
exclusions. Published outcome-derived eligibility is applied only through
predefined, source-linked custodian flags; baseline amplification is applied only
under the frozen baseline-negative rule after approved call release.

1. Begin with the source's 160–300 mg monotherapy paired cohort only. Require
   independently reviewable participant aliases, pair/sample IDs, source cohort
   membership and overlap reconciliation. One patient cannot enter twice through
   different aliases, publications, assay runs or timepoints. Unknown identity or
   cohort independence is an eligibility unknown, not a new independent patient.
2. Confirm metastatic, RAS-mutant ductal pancreatic histology and second-or-later
   line treatment. Apply the paper's acquired-resistance rule: initial CR, PR or
   SD with progression-free survival greater than three months, followed by
   progression. Do not read response values during this phase: a later controlled
   extractor supplies a source-linked eligibility flag and exact source rule.
   Three months is not silently converted to 90 days. Borderline definitions or
   unresolved criteria require scientific adjudication before extraction.
3. Require documented daraxonrasib monotherapy, prior systemic therapies and
   prior RAS-inhibitor exposure; record protocol-permitted prior exposure without
   introducing an unsupported exclusion. Unknown history remains eligibility
   unknown. Inseparable combination exposure, other inhibitors, other studies,
   non-PDAC histology and known failure of the published criteria are exclusions.
4. Record every dose segment, change and interruption over the relevant exposure.
   For this stricter primary plan all administered doses must lie in 160–300 mg;
   dose reductions below 160 mg, escalation from lower doses and doses above
   300 mg are excluded, even if the publication groups them by assigned dose.
   Missing trajectories are eligibility unknown. Interruptions are not zero-mg
   cohorts; retain their dates and reasons, and require documented resumption.
   Within-range changes are retained. This conservative additional restriction
   needs explicit human approval; do not invent a dose-effect test.
5. Pretreatment sample: latest collected before first daraxonrasib dose, with
   documented absence of intervening anticancer treatment and source timing.
   Progression sample: earliest qualifying EOT sample linked to the first
   documented progression after the acquired-resistance interval, before any
   subsequent anticancer therapy. When EOT follows progression, require a
   source-linked custodian attestation of unchanged daraxonrasib dose/exposure
   and no intervening therapy between progression and draw. An unknown or
   changed interval is outcome unknown in this conservative prototype; an
   expanded trajectory interpretation requires reviewed implementation before
   execution. Sampling must be clinically linked; no invented
   maximum day window. If EOT preceded progression or timing is unclear, hold for
   adjudication rather than assume EOT equals progression.
6. Sample choice is made from blinded identity/timing metadata before calls.
   Exact duplicate rows collapse with an audit count. Conflicting repeated IDs,
   ambiguous same-time samples, unresolved aliases or pairing stop that patient's
   eligibility. Never pick the more positive or more sensitive repeat. Assay
   technical replicate consolidation must follow a documented original reporting
   rule; it is not a free analyst choice. Preserve every selection/exclusion in
   the audit trail.
7. Require baseline somatic detection as published, then amplification-specific
   assay version, KRAS coverage, validated calling rule and sensitivity, sample
   adequacy/QC and interpretability at **both** timepoints. Guardant Infinity is a
   platform name, not a frozen assay version. No threshold is invented here;
   evidence must support its exact version and specimen context. No transfer
   across versions without supporting evidence and scientific approval. A
   threshold or low tumour fraction can change detectability without change in
   the underlying biology.
8. Baseline-positive amplification is a distinct flow category excluded from the
   primary risk set, never a newly detectable event. Unresolved baseline call,
   sensitivity, QC or eligibility is eligibility unknown. After baseline-negative
   eligibility is established, failed/missing/indeterminate progression calls or
   progression amplification QC are outcome unknown. Known valid progression
   positive and negative calls are both retained in the primary denominator.
   A blank cell is not a negative call. Malformed records fail validation rather
   than silently becoming missing.

## Assay and access gates

See [public methods](public-methods.md), [provenance/access manifest](provenance-access.json),
[eligibility schema](eligibility.schema.json) and [prior knowledge](prior-knowledge.md).
The schema is a **synthetic eligibility-contract prototype**, not permission to
load clinical rows. Evidence references must eventually resolve to exact permitted
source records independently reviewed by a second person. Synthetic assertions
cannot satisfy a clinical evidence gate.

Required extraction has two stages, neither authorized by this preparation:

- A controlled custodian, under separately approved access/contact authority,
  prepares a minimal pseudonymous identity, pairing, overlap, histology, treatment,
  dose, timing and per-timepoint amplification-assay metadata extract. Response
  eligibility is a rule-linked flag; KRAS amplification calls, other alterations,
  individual response measurements and survival values stay concealed. If those
  metadata cannot be separated from outcomes, stop and propose a reviewed
  controlled extraction; do not open the mixed table.
- After human approval of the frozen protocol, exact permitted files and hashes,
  licensing, assay rules, source-to-schema mapping, candidate/identity/assay audit,
  prospective precision across possible eligible sample sizes and execution
  limits, an independent extractor may provide only
  the two prespecified amplification calls. Final baseline-negative/evaluable
  denominator reconciliation follows this approved call release using the frozen
  rules and an independent review; it cannot be completed from masked metadata
  alone. Raw sequencing, broad variant
  matrices and held-out datasets are outside this design. Clinical data stays
  outside Git under approved access controls.

At present no independently reviewable clinical identity/overlap audit, complete
exposure history or amplification version/sensitivity/QC evidence is established.
No patient-level denominator is certified. Missing access or assay evidence is a
negative qualification finding, not a biological negative result.

## Reporting, uncertainty and sensitivities

Report numerator `k` (selected baseline-negative evaluable patients with valid
progression-positive calls), denominator `n` (same eligible patients with valid
positive or negative progression calls), `k/n` and the exact two-sided 95%
Clopper–Pearson interval. For `n=0`, report not estimable with no point estimate
or interval. For boundary counts use the exact beta/binomial-tail solutions.
Report counts as well as percentages; round only display, retaining full values.

Provide participant flow from candidate records through duplicate reconciliation,
known exclusions by reason, eligibility unknown, baseline positive, eligible
baseline negative with outcome unknown, and primary positive/negative. The
mutually exclusive flow must reconcile; also provide overlapping reason counts
without pretending those sum to unique participants. If identity/independence cannot be certified, withhold the
primary estimate and all participant-based bounds; any row/label counts are
provisional, not a clinical denominator. Report selected and discarded
sample counts, dose changes and missing metadata by field. No new patient count
may be inferred from repeated measurements.

Primary complete-case uncertainty is conditional on the selected evaluable
cohort, not all trial participants or all PDAC patients. Independence and common
binomial-rate assumptions are working descriptive assumptions; selection,
heterogeneous prior therapies, exposure, sampling, tumour fraction and detection
limits may limit generalization. No causal adjustment or post hoc model is added.

Prespecified sensitivity outputs, all descriptive and labelled secondary:

- Let `u` be otherwise eligible baseline-negative patients with outcome unknown.
  Report identification bounds `k/(n+u)` to `(k+u)/(n+u)` and the exact interval
  for each all-negative/all-positive completion. These are missingness scenarios,
  not confidence limits for the observed complete-case estimand.
- Keep `e` eligibility-unknown patients separate. If distinct patient identity is
  established, report optional outer bounds assigning all `e` plus `u` to eligible
  non-events/events. If identity is unresolved, withhold these numerical bounds;
  report unresolved records and possible duplicate clusters. Never include
  patients with confirmed selected-baseline amplification in either sensitivity
  risk set, including those whose other eligibility fields remain unknown.
  Synthetic fixtures retain earlier unselected baseline-positive calls to check
  selection invariance. Any later clinical disclosure of such history requires a
  separately approved custodian-derived flag in the exact permitted-input
  specification, without releasing additional raw calls; it is not part of the
  two-call release authorized by a future approval of this draft as written.
  Such history does not automatically replace the prespecified selected-baseline
  classification or imply biological absence.
- At later approved execution report a fixed-dose-only restriction (no within-range
  changes), a same-assay-version restriction, and a documented dual-timepoint-QC
  restriction. No outcome-driven version/sensitivity cutoffs or threshold tuning.
  For alternative legitimate baseline/progression selections, report only a
  separately reviewed, outcome-blind rule or unresolved-selection bounds; do not
  substitute a post hoc pair. The synthetic prototype exercises selection and
  missingness mechanics; these clinical sensitivities still require input mapping
  and approved execution code before use.

No subgroup significance tests, survival models, dose-effect comparisons, broad
mutation discovery or clinical recommendations. There is one descriptive primary
endpoint and no significance-testing family. Any later additional testing needs
a separately approved endpoint and multiplicity plan. No pooled estimate or
sensitivity may be promoted to primary after outcomes are known.

## Prospective precision and stopping

[Precision report](precision.md) evaluates possible eligible sample sizes without
clinical observations. Planning values are not observed outcomes. At most 44
candidate pairs does not imply adequate precision after exclusions. The human
reviewer must approve a precision claim before execution; narrow estimation or
absence claims cannot be rescued by including lower-dose or other-drug cohorts.
No sample-size-dependent continuation or optional stopping on observed calls.

Stop if provenance/rights, independence, pairing, eligibility, amplification
interpretation or input integrity cannot be independently verified; if an input
contains additional outcomes; or if the two implementations disagree. Record
negative and unresolved findings. Freeze protocol and input manifest hashes
before access; an amendment creates a new reviewed revision with reasons and
explicit exposure log, never silently rewrites the original plan.

## Implementation boundary and operations

[analysis.py](analysis.py) is deliberately unregistered and disabled for patient
input. Its only CLI numerical route consumes bundled hash-bound synthetic
fixtures. A `synthetic` label is not de-identification or authority; real records
must never be supplied to any helper. No download, arbitrary input path,
activation switch, scheduler hook or new model allowance is provided. Later
clinical execution requires a separately reviewed implementation change.

Use the existing Phase 1 environment; no package installation or upgrade.
[Validation](validation.md) records exact commands, versions, hashes, independent
checks and resource use. All data in fixtures are invented and visibly synthetic.
All direct dependencies are pinned in `requirements-validation.txt`; the complete
observed environment is retained in the validation evidence. No randomness is
used. Exact-binomial verification uses an independently written
incomplete-beta implementation and known reference cases, not patient evidence.

Operational preservation is a static scope claim, not a new live health audit:
`phase2/` and all existing endpoints, executable catalogs, queues, frozen runtimes,
launchd ownership, job custody, health probes, operator/scientific holds and
PCR-005 receipts are unchanged. No runtime status command is used because some
can initialize state. Preserve one PDAC consumer, at most two shared research
cores, one-thread numerical libraries, 30 GB free-space floor, 250 MB runtime
budget and 1 GB sampled memory ceiling, plus Home Assistant, collector and
A398769 coordination. Synthetic preparation uses one bounded local process and
adds no raw-sequencing pipeline, GPU task, paid service or unattended model turn.

Rollback is simply withholding/discarding this unmerged branch; there is no
runtime migration. The delivery is a draft PR for review. Human scientific
approval, exact input/access authority, version-specific assay approval,
precision acceptance and bounded execution remain prerequisites; external
contact, controlled access, additional spend and publication keep their existing
gates. Human scientific review is required before publication. Do not merge as
part of this task.
