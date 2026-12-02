# Phase 2 scientific gates

**Current review, 2 December 2026:** the [five-stream scientific milestone](milestone-2026-12-02.md)
records newer primary-source findings, completed RNA implications and current
worker pauses. Read it alongside the gate requirements below. The 29 November
observations remain historical evidence; they are not the current worker status.

Metadata/source review on 29 November 2026. Baseline: merged audit commit
`c34d7fdf1b6be26cf4923bf7ebb81688e1db10c6`, preserved in main
`b9831327c716a243c8f1837219733afd59623c44`. This is a bounded source review and
protocol preparation, not a new analysis of research outcomes. Real jobs remain
paused. The observations below distinguish retained receipts, newly read source
metadata, and unresolved checks. No individual response values or donor mappings
were imported. No author contact occurred.

## PCR-001: full-score recovery and development reproduction

**Gate: blocked for the original 130-gene external test.** The merged
[pharmacotyping audit](../../datasets/pharmacotyping.md) reports 123 uniquely
matched symbols and seven absent symbols: **CENPX, CNOT9, ESS2, MAIP1, NSD2,
RCC1L, SELENOI**. Its frozen HGNC 2 October 2026 check found no previous/alias
symbol recovery. These counts were read from the accepted audit, not recomputed
in Phase 2. The historical checker is SHA-256
`3d3d0a41a60b2c3bc8fbd3d15dc919b886e2e6a14ddc152fea83fa867bf9d58d`.

The audit's identity join is 39 gemcitabine-screened organoids, 38 ductal and one
ineligible IPMN; all 38 ductal identifiers join expression and histology, with one
sample per source-reported patient. This is within-study accounting, not proof of
independence from Tiriac donors. Preserve exact joins, unknowns and exclusions;
never merge by approximate names. The specimen-selection rule must be locked
before any held-out analysis. Related passages and donor derivatives remain one
biological unit.

The 29 November source search examined the named accession and its linked
BioProjects using `"GSE194249" expression counts FPKM matrix` and
`"GSE194249" "CENPX"`. Official [GEO metadata](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE194249)
and [PRJNA799993](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA799993) identify one
processed expression file, `GSE194249_PDPCOs_FPKM.txt.gz`: TopHat/hg19 alignment,
Cufflinks FPKM, and filtering of genes below 1 FPKM in all 87 samples. GEO reports
15,819 protein-coding genes; the accepted file audit counted 15,609 distinct
symbols. Those definitions/counts need reconciliation. They do not justify
imputing absent genes as zero. Raw sequence is unavailable through GEO.
[PRJNA801501](https://www.ncbi.nlm.nih.gov/bioproject/801501), linked to GSE195623,
points transcriptomics back to GSE194249 and raw material to controlled NODE
OEP001744. It is not a verified replacement expression matrix. No permitted,
complete processed matrix for the same 38 organoids was verified in this bounded
search. This does not establish that none exists.

Rights and transformation checks remain separate. [Shi's article](https://pmc.ncbi.nlm.nih.gov/articles/PMC9023604/)
is CC BY 4.0 with third-party exceptions; its raw-data access conditions are not
superseded by that article licence. Retain original terms for the specific
processed file; do not fetch controlled raw sequencing or redistribute gene
vectors. The accepted audit records CC BY 4.0 for versioned Tiriac S4/S5.
Public accessibility alone is not clearance for a different downstream use.

For development, [Tiriac S5 v1](https://doi.org/10.1158/2159-8290.22533046.v1)
contains 225 scored GEM rows, of which the accepted methods mapping retains 130
negative-correlation genes. The published score averages their standardised
expression; correlations are feature-selection statistics, not fitted weights.
Higher score predicts lower AUC. The exact expression transformation and
standardisation reference, the development expression/response intersection,
and a published numeric reproduction target with rounding tolerance must be
resolved and committed before running the development analysis. The 66 measured
development cultures are not automatically 66 independent matched donors.
See [assignment 1](../codex-assignments.md) and
[prior-art review](../../literature/pharmacotyping-novelty.md).

**Next assignment:** after the pause, acquire only approved, hash-pinned public
metadata/expression inputs; independently verify coverage and specimen joins
without loading held-out response magnitudes. Resolve the source scoring rule
and a development-only target before running its controls. Log/export aggregate
eligibility only. **Stop:** absent genes, ambiguous normalisation, missing rights,
donor ambiguity or failed controls. A 123-gene score needs Luke's explicit
approval and a separate protocol. Original discovery and held-out association
testing remain closed. Illustrative responses already present in prior papers
are prior exposure and require a locked exemplar-exclusion sensitivity.

## PCR-002: measured dependency confirmation

**Gate: blocked; no duplicate feasibility computation.** Reuse
[the accepted receipt](../../datasets/organoid-feasibility.json), SHA-256
`ada5cdde1499fa00f9a685e792e7b1cd7898f8bf77a6e27df4a488aada231e89`.
It gives four Sanger pancreatic donors with expression and knockout measurements,
all source-annotated as having no Broad overlap: one explicitly ductal and three
adenocarcinoma-unspecified. Eighteen additional expression-only pancreatic
models cannot supply missing dependency outcomes. The existing Broad estimate
is published prior art, not a new result. See
[feasibility](../../datasets/feasibility.md) and
[overlap register](overlap-register.tsv).

**Next assignment:** seek a genuinely donor-independent measured cohort; verify
histology, CDS1 expression, CDS2 perturbation, assay quality and donor/source
relationships. Lock an informative effect/precision objective before effects
are inspected. **Stop:** reused/unknown donors, predicted rather than measured
dependencies, insufficient paired observations or unresolved endpoint. The
four-donor ceiling cannot establish a sufficiently precise confirmation. No new
PDAC-only association was calculated.

## PCR-003: one inhibitor-specific resistance marker

**Selected marker:** emergence of KRAS H95D/Q/R on a KRAS G12C background during
adagrasib monotherapy. [Awad et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8864540/)
reported this inhibitor-specific resistance family and cell-based evidence;
their clinical cohort contained 38 lung, colorectal or appendiceal cancers,
not PDAC. Sotorasib is not an interchangeable exposure for this marker.

**Candidate external cohort:** [Dilly et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11528210/),
DOI 10.1158/2159-8290.CD-24-0177, reports paired pretreatment/end-of-therapy ctDNA
in 22 PDAC patients: eight adagrasib and fourteen sotorasib. One adagrasib patient
had primary progression, giving an upper bound of seven acquired-resistance
pairs before locus/assay-evaluability exclusions. This upper bound is an inference
from reported cohort categories, not a newly calculated endpoint. The paper
reports no drug-binding-site mutations in its PDAC cohort. Its pooled cross-study
comparison reuses earlier cohorts and cannot be treated as new independent data.
Supplementary Table 1 is the candidate original-cohort manifest; Table 2 is pooled.
Other raw data require author request. The papers supply plausible source and
tumour-type separation, but no new individual-level independence adjudication was
performed here.

**Gate: candidate pair identified, confirmatory analysis blocked.** Required
manifest fields are inhibitor, baseline allele, monotherapy and prior exposures,
donor pseudonym/pair key, pretreatment/progression dates, progression definition,
assay/locus coverage, detection limits, baseline/progression evaluability and
source cohort. The prospective endpoint is newly detectable H95D/Q/R among
adequately assayed, previously marker-negative, acquired-resistant adagrasib
pairs. Baseline-undetectable tumour DNA or missing locus coverage is unknown,
not absence; plasma cannot establish tissue histologic transformation. Retain
the family definition without selecting the best mutation after outcomes.

**Next assignment:** review rights and the original-cohort supplement metadata,
verify pairing and assay evaluability, and decide whether precision supports a
descriptive replication only. Public patient-level values were not downloaded.
**Stop:** unverified permissions/pairing, pooling sotorasib, overlap with source
discovery, unknown detection limits or inadequate precision. No new negative
biological result follows from this source review. Searches on 29 November used
`pancreatic cancer KRAS G12C inhibitor acquired resistance paired baseline
progression biopsy R68S Y96C study`; this was a bounded lead check, not an
exhaustive systematic review.

## PCR-004: one published combination dataset

**Candidate:** [Driehuis et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6936689/),
DOI 10.1073/pnas.1911273116, original combination screen. The paper specifies
eleven unique pairs, seven half-log doses over a 1,000-fold range with a fixed
anchor, and 72-hour exposure. Its interaction endpoint is expected minus
observed fitted AUC, summarised over biological replicates. This is a fixed-anchor
design, not a full two-dimensional dose matrix. The separate 76-drug single-agent
screen does not constitute combination evidence.

| Required field | Qualification status |
|---|---|
| Compound identity | Named library/anchor drugs documented; proposed pair trametinib + gemcitabine. Exact tested pair, salt/form, supplier/catalogue and dose units require source-table verification. |
| Single-agent and vehicle controls | Required by the author's expected-response comparison; matched control wells and their provenance not independently verified here. |
| Dose grid | Seven-point half-log library curve and fixed anchor documented; actual concentrations and anchor dose not yet extracted. |
| Exposure/readout | 72-hour exposure documented; exact normalisation and per-plate control handling require methods verification. |
| Biological replicates | Paper refers to biological replicates; independent experiment identifiers, count per pair and technical replicate collapse remain unverified. |
| Independent measurements | Published experimental combinations exist. Donor overlap, histology (collection includes pancreas/distal bile duct) and cross-laboratory replication are unresolved. |
| File rights and accessibility | Public article/supplement links identified; no raw measurement redistribution permission assumed. PNAS/PMC supplement access failed during this review. |

**Gate: not yet qualified for a synergy run.** The primary replication model
will be the publication's exact delta fitted-AUC definition, conditional on
recovering its expected-response function, controls, fitting and integration
bounds before viewing outcomes. No Bliss, Loewe or ZIP result may be silently
substituted. A later model comparison needs a separately frozen estimand and
qualifying measurements. No interaction score was calculated.

**Next assignment:** obtain the methods supplement and permitted replicate-level
combination measurements; verify the named pair and all table fields, then lock
the exact model, exclusions, uncertainty unit and independent reproduction target.
**Stop:** only single-agent data, absent controls, ambiguous concentrations or
biological replicates, unverifiable histology/identity, or unavailable raw values.
This is a precise qualification blocker for this candidate, not a claim that
PDAC combination datasets do not exist. Queries were `Driehuis pancreatic
organoid drug combination synergy dataset single agents dose matrix 2019 76
drugs`, `"pnas.1911273116" "biological" "replicates"`, and
`"pnas.1911273116" "anchor" concentration`.

## Reasoning decisions requiring review

| Question | Evidence | Competing interpretations | Decision / owner |
|---|---|---|---|
| Can the seven missing genes be filled with zero? | Filtered FPKM metadata; accepted alias audit gives no recovery. | True low expression versus annotation/filtering loss. | No imputation. Find measured complete input; Luke decides any reduced-score protocol. |
| Does absence of a published H95 event confirm lack of resistance? | Small PDAC subgroup, multiple assays and detection limits. | Biological absence versus limited observability. | No confirmatory inference; qualify evaluability and precision first. |
| Can an arbitrary synergy model reproduce Driehuis? | Fixed-anchor curves and delta fitted AUC. | Published replication versus a different interaction estimand. | Recover exact original model or retain blocker. |

The runner records these questions and releases blocked slots. It cannot answer
them with model calls, modify its own method, or expand the research mandate.
