# Jaaks pancreatic rescreen: eligibility before outcomes, 12 December 2026

**GO for a bounded, outcome-masked protocol/metadata qualification of a published
classification-repeat experiment. NO-GO for numerical execution, a novel synergy
claim, or general PDAC reproducibility inference at this stage.** This review
changes one input fact: custodian records identify original **and validation raw
measurements**, rather than fitted responses alone. It does not verify their
contents, independent experimental units, or permission for a proposed use.

Scope follows `AGENTS.md`, `RESEARCH_ETHICS.md`, `LICENSING.md` and
[the PCR-004 gate](../../phase2/scientific-gates.md#pcr-004-one-published-combination-dataset).
Jaaks is a different candidate and interaction definition from Driehuis; it cannot
silently substitute for the frozen Driehuis delta-fitted-AUC reproduction. No
outcome-bearing dataset, supplementary-results file, patient data, measurement
array or glossary workbook was downloaded/opened. No fitting, classification,
licence decision, contact, assay, optimisation or model execution occurred.

## Primary methods and what they establish

Primary article: [Jaaks et al., Nature 603, 166–173 (2022), DOI
10.1038/s41586-022-04437-2](https://doi.org/10.1038/s41586-022-04437-2).
The [author-institution PDF](https://iris.unito.it/retrieve/e27ce434-ce2d-2581-e053-d805fe0acbaa/Jaaks%20Bertotti%20Trusolino%20Garnett%20Nature%202022.pdf)
was readable through the web PDF reader. Page numbers below are PDF pages,
starting at 1; Methods begins on page 9.

| Fact | Exact primary locator |
|---|---|
| Rescreen: 59 combinations, 29 pancreatic lines. Within-screen: 2–18 biological repeats in five pancreatic lines; technical measurements usually triplicate. | p10, Reproducibility, first two paragraphs |
| Plate monotherapies: five anchor replicates per concentration; four library curves. Primary combinations: one curve replicate. | p9, Compounds, final paragraph |
| Shared plate blank/negative normalization; anchor mean; combination fits borrow library-derived cell-line parameters and anchor ceiling. | pp9–10, Curve fitting |
| QC: DMSO CV≤0.18; Z′>0.3 per plate and mean>0.4 per set; insensitive positive controls use blanks; RMSE>0.2 excluded. | p9, Assay plate quality control; pp9–10, Curve fitting |
| Bliss expectation multiplies anchor and library viability. Require combination IC50<2×maximum library concentration and either log2 potency shift≥3 or efficacy shift≥0.2. | p10, Classifying synergy |
| Replicate votes: at least half synergistic; either anchor concentration suffices. | p10, Classifying synergy |
| Published screen comparison averages within-screen responses; reports per-tissue F-score/recall/precision and false-call distances from synergy thresholds. | p10, Reproducibility; Extended Data Fig.3c–f |
| Follow-up selected frequently synergistic combinations. | main text p167, Landscape of drug interactions |

**Interpretation and remaining premises.** The paired object should be the same
model and the same drug/dose/orientation definition measured in two identified
screen events. Different cell lines are different contexts, not independent
repeat measurements of one condition. The reported pancreatic panel size is not
an independently verified PDAC-only denominator. It must not be multiplied into
an eligible repeat count before identity, missingness, QC and histology checks.

Biological-repeat wording is evidence of the authors' design intent, not a
verified event/plate join. The first unresolved scientific implication is whether
available records distinguish repeat events and pair the intended original and
validation scores. Raw recalculation additionally requires monotherapies and
plate controls to be linked separately. Plate-derived normalization and borrowed
fit parameters can make rows statistically dependent; a list of rows is not a
list of independent units. Same-screen controls must not be reused across
original/validation labels without provenance. No claim of cross-laboratory or
new-donor replication is established. Biological independence is not required for
a narrowly labelled technical-repeatability description; that question still
requires real repeat identities rather than duplicated exports.

Before outcomes, fix the hierarchy of averaging, per-repeat classification,
majority voting and anchor aggregation. Thresholding an averaged score and
averaging thresholded calls are generally different estimands. The reproduction
must identify which deposited fields implement the published hierarchy rather
than quietly choosing the more favourable operation.

## Custodian inventory: files claimed available, none opened

All links below point to **metadata**, version 1. Decisive fields are `doi`,
`version`, `description`, `license.{value,name,url}` and
`files[0].{id,name,size,is_link_only,supplied_md5,computed_md5}`.
Every listed file has `is_link_only=false`; its two provider MD5 declarations
agree. Those declarations are not downloaded-file verification.

| Figshare record | File ID / bytes | Declared role | Provider MD5 |
|---|---:|---|---|
| [16843597.v1](https://api.figshare.com/v2/articles/16843597/versions/1) | 34006655 / 198,893,607 | Original fitted CSV | `786589e5eb556670cc7d24356487f8fd` |
| [16843600.v1](https://api.figshare.com/v2/articles/16843600/versions/1) | 34007258 / 11,774,397 | Validation fitted CSV | `7cbc398261624ff3d9965669c1645a51` |
| [19141916.v1](https://api.figshare.com/v2/articles/19141916/versions/1) | 34010816 / 60,669,525 | Original raw CSV ZIP | `5b9c96d6ff3ea4645969e6ca3f7dea74` |
| [19141922.v1](https://api.figshare.com/v2/articles/19141922/versions/1) | 34010828 / 8,577,816 | Validation raw CSV ZIP | `c7c876f15dc57a6342660900589f1631` |
| [19141919.v1](https://api.figshare.com/v2/articles/19141919/versions/1) | 34010822 / 4,833,292 | Original matched Day-1 CSV ZIP | `f1672d26338d6fb7583fbe77ad7eb6a0` |
| [19141928.v1](https://api.figshare.com/v2/articles/19141928/versions/1) | 34010831 / 2,160,197 | Validation matched Day-1 CSV ZIP | `6e5ec97ff86c94fadccd96afcbf024f4` |
| [16895371.v1](https://api.figshare.com/v2/articles/16895371/versions/1) | 34006715 / 12,193 | `Glossary.xlsx` | `8706ea6fbab6dce6210697e8849c6dbf` |

The fitted-record descriptions generically call their contents supporting raw
data, but their actual `files[0].name` ends in `fitted data.csv`. Separate raw
ZIP records remove the need to infer raw availability from that wording. The
Day-1 descriptions explicitly associate their files with the respective screen;
this is a custodian claim of matching, not a verified per-plate mapping.
The raw-file descriptions and the article's Curve fitting section say
fluorescence, whereas its Screening section specifies luminescence. Preserve
this terminology discrepancy within the article and deposit; the schema/assay
provenance must resolve what the raw field measures.

**Rights remain scoped and unresolved for the proposed use.** All seven current
versioned metadata responses return null for the three `license` fields. Their
`description` gives non-exclusive, non-transferable internal research/education
permission and excludes significant-data resale and commercial-service provision.
This is a specific deposited-data statement, not unrestricted CC BY permission.
An [NLM secondary catalogue record](https://datasetcatalog.nlm.nih.gov/dataset?q=0002842151)
labels the original raw deposit CC BY 4.0 while also displaying the restrictions.
The article itself has a CC BY 4.0 notice; neither that notice nor a secondary
index resolves the deposit's current terms. No legal incompatibility or prohibited
internal use is inferred here. A review must state the intended local analysis,
retention and report/redistribution scope against the exact deposit statement
before approving outcome access. No publication or data redistribution is
proposed by this record.

## Comparator, estimand and novelty boundary

The intended PANC-1 comparator is **Pourmousa et al. 2025**, [DOI
10.1038/s41467-025-56818-6](https://doi.org/10.1038/s41467-025-56818-6), not the
separate 2021 PANC-1 study. Its primary *Data overview*, Fig.2 caption and
*Combination screening* methods describe 496 combinations from 32 selected
active compounds, duplicate 10×10 matrices in one cell line. The *Synergy
quantification* section and *Data overview* select gamma after comparing duplicate
variability across metrics. Fig.2 already reports duplicate-score correlation.
These statements were cross-checked against the primary publisher's indexed
text; the companion PANC-1 review owns file-level qualification.

| Decision issue | Jaaks | PANC-1 comparator |
|---|---|---|
| Appropriate repeat question | Original-versus-rescreen agreement conditional on the followed-up set | Agreement of within-panel duplicates, conditional on the selected compounds and chosen endpoint |
| Unit to establish | Same model/condition across separately identified screen events | Same condition across separately identified duplicate blocks/events |
| Main selection concern | Follow-up selected using original response; cannot estimate unselected-screen reproducibility | Active-compound selection plus choosing gamma using these duplicates; cannot treat it as an independently chosen measurement property |
| What breadth cannot establish | Distinct cell lines do not become repeats or prove independent donors/PDAC histology | A large number of combinations does not create independent cell-line evidence |

**Separate GO/NO-GO calls:**

- **GO:** develop a locked replication/measurement-reliability protocol,
  conditional on the published selection process. Jaaks is the stronger route
  for a between-screen question because it explicitly labels a rescreen and has
  matching original/validation deposit families. This is a feasibility judgment,
  not evidence that all records meet the protocol.
- **NO-GO now:** execute either repeat-classification analysis, claim independently
  established biological repeats, pool gamma with the Jaaks Bliss-shift labels,
  or infer universal PDAC synergy/reproducibility. File-use scope and event/control
  mapping are not qualified. No threshold, endpoint or uncertainty method was
  changed by this review.
- **NO-GO for a novelty claim:** Jaaks already asks whether classifications recur
  across screens and examines false-call distances from the thresholds. Reproducing
  either calculation is a published-result reproduction.
  A more specific disagreement/uncertainty question could still be useful, but
  its difference from prior work must be stated and searched before outcomes;
  new terminology, another metric or a new plot is not enough.

The smallest reopening evidence for a **supplied-score classification** description
is an outcome-masked glossary/header/provenance extract identifying the same
model/drug/dose/orientation across the original and validation screens, the
meaning of each reported score/class, aggregation already applied, exclusions
and genuine repeat-event identity, plus a scoped proposed-use disposition. It
must distinguish a second measurement from a duplicated export. Separate
unaveraged technical measurements are needed only if the chosen question asks
about that lower level; they are not mandatory for a clearly defined comparison
of screen-level published aggregates. This would permit a protocol decision,
not itself authorise outcome access.

A **raw refit or independent-unit uncertainty analysis** additionally needs
experiment/plate IDs, technical-replicate and well keys, matched monotherapy and
control mapping, doses/units and QC provenance. Controls must remain with their
actual event. A supplied-score agreement description cannot validate upstream
normalization or establish independent experimental errors. Freeze exact
exclusions, unit, endpoint, threshold hierarchy, tolerance and independent
verifier before outcomes; justify any compound/model/plate clustering in that
protocol rather than treating rows as independent by default.

Bounded novelty queries on 12 December 2026 included `Jaaks 2022 59 drug
combinations 29 pancreatic cell lines PANC1 replicates Nature`, `Jaaks 2022 drug
combinations pancreatic cancer data license raw data figshare`, `"Jaaks"
"reproducibility" "validation" "classification" pancreas`, and `"Jaaks"
"repeatability" synergy`. The original paper already resolves the broad novelty
claim. Searches also surfaced prediction-model reuses; their existence does not
establish an exhaustive novelty search or change the paired-repeat gate. No
secondary-paper result or numerical value was treated as independent validation.

## Later resource only: AlphaFold Kinome

A relevant primary resource was identified: [Google DeepMind announcement,
10 December 2026](https://deepmind.google/blog/alphafold-kinome-mapping-the-internal-wiring-of-the-cell/),
corroborated by [EMBL's announcement](https://www.embl.org/news/science-technology/alphafold-database-to-integrate-kinase-data/).
It supplies predicted kinase–substrate relationships with confidence measures.
Those predictions could inform a later, separately reviewed computational
annotation question; they cannot establish repeated measured drug responses,
controls, cell-line identity or synergy. No prediction file, model, skill,
software or weights were retrieved or run; no resource licence was adjudicated.

## Retrieval and verification record

Only public article text and custodian JSON metadata were inspected. The direct
Nature page was unavailable in this reader; PMC returned a browser challenge.
The institutional PDF was text-readable through the web tool, but direct binary
retrieval returned HTTP 403; no local PDF hash is claimed. Bibliographic identity
and Methods section names above bind the readable source.

A public Figshare `POST /v2/articles/search` with
`{"search_for":"Jaaks","page_size":100}` returned 69 metadata records; the
single response identified the validation raw and Day-1 records. Only the seven
listed versioned article metadata endpoints were followed. No `download_url`
was requested. Initial sandbox DNS failure was followed by authorised public
metadata retrieval outside that network restriction; it was not a source result.

Metadata responses are retained in private scratch, outside this pull request. Environment:
existing phase1 Python 3.13.15, standard-library JSON/urllib/hashlib; no seed or
scientific computation. SHA-256 checksums below identify **API response bytes**,
not the underlying outcome files. Versioned endpoints have `version=1`; current
API renderings may nevertheless contain mutable catalogue fields.

| Retained response | SHA-256 |
|---|---|
| `16843597-v1.json` | `54f36f56dce9f2914f2f4c97a6c7bd6f62df8818c3657274de8db452921f8f9a` |
| `16843600-v1.json` | `46e34723b29e9245cb0682a112acee45e671b662041562a38beadfdbc70dcb8b` |
| `19141916-v1.json` | `b96416c2c52c920367d401e3bc8c4874ef2f846f3c8d19694d653588338b2a35` |
| `19141922-v1.json` | `c4fc2e94c0b4861b005d27996f8bb5aaad620eab9efe7e630c8fd20a641d5c71` |
| `19141919-v1.json` | `1b531c49f13fac2636ea154bd1d408a87c2410deefa8bd287a615809afd8f0de` |
| `19141928-v1.json` | `67d06d698fd74045872ccb28c3a666dafbdd195acd4754e29c45eb367062a671` |
| `16895371-v1.json` | `097ca4a968341267f0c7852d3b1909267bb192157006e2da7bc77c5ca56ae6bb` |
| `jaaks-article-search.json` | `68e00e6657645db3e9ed1730d53c29769017192c6042e79bf1646907c8e6933d` |

Independent review by the PANC-1/source agent checked all seven record
identities, file sizes, provider MD5 declarations, rights fields and response
hashes, and challenged two source interpretations. The note now explicitly
retains the published false-call/threshold-distance analysis and the
within-article fluorescence/luminescence terminology discrepancy. This author
prepared the eligibility assessment and did not approve a scientific run. No worker, queue, scheduler,
model lane, imported archive or previous reproduction was altered.
