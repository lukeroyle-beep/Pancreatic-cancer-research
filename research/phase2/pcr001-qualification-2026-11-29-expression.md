# PCR-001 expression qualification — 29 November 2026

**Result: the original 130-gene external test remains blocked.** This bounded
primary-source review did not verify a permitted complete expression matrix for
the same 38 eligible Shi organoids. It did identify additional archive and author
code provenance and narrowed the next required input. No expression matrix was
redownloaded, no held-out response magnitudes were opened and no score was fitted
or evaluated.

The starting authority is merged PR #5, main
`027e79744f01f7fe43f056449c13e5e23d41c55c`, and the earlier
[pharmacotyping audit](../../datasets/pharmacotyping.md). Its 38 eligible exact
joins and 123/130 feature coverage are inherited evidence, not fresh counts from
this review. The seven unresolved symbols remain CENPX, CNOT9, ESS2, MAIP1,
NSD2, RCC1L and SELENOI. The earlier HGNC alias-negative result is unchanged.

## What was qualified

| Primary source | Current check and consequence |
|---|---|
| [GSE194249](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE194249) / [PRJNA799993](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA799993) | Direct study-only SOFT metadata and the public supplementary-directory listing both still identify one processed file, `GSE194249_PDPCOs_FPKM.txt.gz`. Metadata last update is 23 February 2022. It describes TopHat/hg19, Cufflinks FPKM and exclusion of genes below 1 FPKM across all 87 samples. Raw sequencing is not available through this GEO series. No unfiltered replacement was listed. |
| [GSE195623](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE195623) / [PRJNA801501](https://www.ncbi.nlm.nih.gov/bioproject/801501) | Direct metadata and directory listing identify two ATAC openness files and one drug-screening AUC file. The latter remained unopened. Transcriptomics explicitly points back to GSE194249; these files do not establish replacement RNA expression. |
| [Author supplementary-file description](https://www.ebi.ac.uk/biostudies/files/S-EPMC9023604/41467_2022_29857_MOESM3_ESM.pdf) and [BioStudies index](https://www.ebi.ac.uk/biostudies/studies/S-EPMC9023604) | The description names eleven data supplements covering clinical/sequencing annotations, mutations, differential-expression/TF/network summaries, drug screening and follow-up. It does not explicitly identify a complete unfiltered expression matrix. Only the descriptive PDF and file inventory were read; no measurement workbook was downloaded. |
| [Shi article, data availability](https://pmc.ncbi.nlm.nih.gov/articles/PMC9023604/#data-availability) / [HRA002013](https://ngdc.cncb.ac.cn/gsa-human/browse/HRA002013) | The article links raw sequencing to GSA-Human HRA002013 and specifies noncommercial use via an MTA. The indexed primary GSA record identifies controlled access, project PRJCA008206 and committee HDAC001136. Direct GSA retrieval failed, so live archive availability was not confirmed. This is an access route to investigate, not permission or a downloaded source. |
| [NODE OEP001744](https://www.biosino.org/node/project/detail/OEP001744) | GEO/PRJNA801501 still names this controlled raw-data route. Its page returned HTTP 403 on direct inspection. No authentication, application, controlled download or author contact occurred. The relationship between NODE and GSA deposits was not independently reconciled. |

The reported **15,819 protein-coding genes** in GEO and the earlier audited
**15,609 distinct symbols** remain an unresolved definition/count discrepancy.
Neither filtering nor an absent symbol proves a biological zero. No imputation,
alias substitution or reduced 123-gene score is justified by this review.

## Author code and alternative-input leads

The article's code link leads to
[Pancreatic-cancer-organoids v1.0.0](https://github.com/amssyqy/Pancreatic-cancer-organoids/tree/v1.0.0).
Its complete Git tree is `7a49f59b0ab58ff051ce88a211b47dd0d83bfe16`, with 39
file blobs; current `main` resolved to the same tree. Selected expression inputs
support PCA, subtype heatmaps and ATAC/RNA networks. Three expression-only plotting
scripts were inspected without execution. Their use of selected figure inputs,
row scaling and capped z-scores does not establish a complete matrix, model
identity or recovery of the seven genes. The numeric inputs remained unopened.

The corresponding [Zenodo record 5784804](https://doi.org/10.5281/zenodo.5784804)
is version `v1.0.0`, published 16 December 2021, and declares `other-open` rather
than a specific licence. No licence file appears in the inspected Git tree.
Consequently neither permission to reuse figure data for the proposed test nor
a reproducible seven-gene recovery is established. No author source code or data
was copied into this repository. The
[metadata receipt](evidence/pcr001-qualification-20261129/author-expression-metadata.json)
pins each inspected source and candidate input by Git blob SHA-1 and size.

## Concrete next input and acceptance test

Prepare a **processed-expression request specification**, without sending it:

1. An unfiltered or otherwise complete processed baseline expression matrix for
   the exact 38 organoid specimens already joined by the blinded audit, with all
   130 signature genes measured, including the seven unresolved symbols. A
   permitted whole-cohort matrix may be supplied if it includes those specimens.
   No gemcitabine response values are needed for this stage.
2. A separate stable model/sample/passage mapping to the existing GEO and
   supplementary identifiers, plus repeated-donor and collection-site provenance.
   Store any individual mapping outside Git and report aggregate eligibility.
3. Gene identifiers and annotation release, reference build, quantified units,
   exact filtering/aggregation rules, and processing software versions. For each
   missing symbol, distinguish not measured, annotation mismatch, filtered and
   observed low/zero expression. Reconcile the two published gene counts.
4. Explicit permitted-use/redistribution terms, release date/version and an
   integrity checksum. An article licence or public URL alone does not resolve
   the specific processed-file use conditions.

Once such a file is available and its use is cleared, a bounded blinded checker
can hash it, validate schema, require exact specimen joins, detect duplicate
genes/donors, and test complete 130-gene coverage. Its primary qualification
endpoint should be **all 130 genes uniquely measurable for every retained
specimen**; exceptions remain listed failures, not silently discarded models.
Commit that checker/protocol before inspecting a new matrix. Stop if identity,
rights, coverage or processing is unresolved. Complete data qualification still
does not release held-out response analysis: scoring reference, a development-only
reproduction target and precision objectives need their own review.

This request specification is ready for review; no message was sent. There is
currently no verified source to enqueue as a complete-expression acquisition
job. Background polling or recomputing the earlier missing-gene result would
not remove this scientific blocker.

## Reproducibility and limits

[Expression metadata evidence](evidence/pcr001-qualification-20261129/expression-metadata.json)
records source URLs, observation times, response lengths and SHA-256 hashes,
environment, retrieval operations, queries, access failures and negative results.
Retrieval used Python 3.14.4 standard-library HTTP requests with fixed size/time
bounds. The small descriptive PDF was read with Apple's PDFKit after finding
`pdftotext` and Python PDF readers unavailable; no environment was changed.
No stochastic analysis was performed, so a random seed is not applicable.

The search covered the named accessions, their direct related archives, article
supplements and versioned author code. It was not an exhaustive literature or
data census. Failed access and unverified candidates remain unknown, not evidence
that a complete matrix does not exist. This is real source/data qualification,
with no new biological result or clinical implication. Human scientific review
is required before publication or a changed analysis mandate.
