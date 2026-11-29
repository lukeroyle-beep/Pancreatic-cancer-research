# PCR-001 scoring qualification — 29 November 2026

**Decision: source qualification progressed; score reproduction remains blocked.**
This is a methods and public-metadata review on merged PR #5
(`027e79744f01f7fe43f056449c13e5e23d41c55c`), not an expression analysis or a
new drug-response result. No expression matrix, raw sequencing or individual
response table was downloaded. A source PDF containing response plots was
retrieved solely for attempted S8 page isolation; no plot was viewed and no
response magnitudes were extracted or analysed. No model was fitted and the
frozen runtime/ledger was not changed.

## What the original source establishes

[Tiriac et al., 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC6125219/),
DOI `10.1158/2159-8290.CD-18-0349`, specifies STAR 2.5.2b / GENCODE 27,
RSEM 1.3.0 gene counts and DESeq2 1.14.1 normalisation. The pharmacotranscriptomic
step considers the 10,000 most variable expressed genes, filters Spearman
associations at p < 0.01 and selects sensitivity genes with rho < −0.38.
It ranks mean signature-gene z-scores from high to low. Thus higher score means
greater sensitivity and lower AUC. Correlations select features; they are not
regression weights. The variance-stabilising transformation is explicitly
described for PCA, not established as the scoring transform by that passage.

The versioned [S5 legend](https://doi.org/10.1158/2159-8290.22533061.v1)
confirms that S5 contains gene–AUC correlations and that the downstream
signatures retain the negative-correlation genes. The accepted earlier audit
found 130 such GEM genes among 225 scored rows; those counts were reused, not
recomputed here. [S5 v1 metadata](https://api.figshare.com/v2/articles/22533046/versions/1)
again identifies file `39996292` and CC BY 4.0. S4 v1 metadata identifies
`39996295` with the same licence; neither workbook was downloaded in this run.

## First unresolved scoring step

“Mean z-score” alone does not identify the complete portable algorithm. The
following remain unresolved in the inspected source passages and legends:

| Required specification | Unresolved point |
|---|---|
| Input scale | Whether scoring uses size-factor-normalised counts directly or an additional explicitly defined transformation; no log offset was recovered. |
| Standardisation reference | Which samples determine each gene's mean and standard deviation; no frozen per-gene reference parameters were recovered. |
| Implementation conventions | SD divisor, zero-variance handling, duplicated gene identifiers and missing genes. |
| Development sample set | Exact expression–gemcitabine intersection and donor grouping; the 66 drug-screen cultures do not establish 66 expression-matched independent donors. |
| Numeric control | A published scalar GEM score–AUC target, exact sample set and evidence-based rounding tolerance have not been verified. |

The [figure legends](https://doi.org/10.1158/2159-8290.22533067.v1) identify S8
as the workflow and S9/S10 as gene-correlation/signature displays. They do not
supply a scalar validation target. Figure 6A is a possible **development-only
figure reproduction** candidate, not a verified numerical acceptance test.
Its AUC display caption does not resolve the gene-expression transformation.
No target or tolerance is preregistered by this note.

The full figures file was located as version
[`10.1158/2159-8290.22533064.v1`](https://doi.org/10.1158/2159-8290.22533064.v1),
file `39996310` (28,684,461 bytes). After the legend review, one bounded attempt
retrieved this source PDF and matched its provider MD5, solely to isolate the
S8 workflow page. PDFKit found 13 pages but no text-extractable anchored S8
label. Consequently no page was rendered or inspected, and no response plot
was viewed or parsed into analysis. The PDF remains outside Git. This is an
unsuccessful isolation attempt, not verification of S8's diagram. The small
figure/table legends were retrieved and their provider MD5s independently
matched. The exact S8 diagram remains uninspected.

## A newly verified development-data provenance issue

The live GDC API reports **55 open Gene Expression Quantification files**, all
with workflow **STAR - Counts**, for `ORGANOID-PANCREATIC`. Its status endpoint
reports **Data Release 46.0, 10 August 2026**, API tag 8.5.0. The aggregate sample
type is uniformly `next generation cancer model`; that does not independently
identify tumour versus normal cultures or the drug-screen intersection. The
query used `size=0`, returning no case or sample identifiers. Exact requests and
response hashes are retained in the [source receipt](evidence/pcr001-scoring-20261129/sources.json).

Current [GDC pipeline documentation](https://docs.gdc.cancer.gov/Data/Bioinformatics_Pipelines/Expression_mRNA_Pipeline/)
describes STAR counts plus TPM/FPKM transformations and GENCODE 36. This is not
the original paper's RSEM/GENCODE 27 processing identity. **Inference:** even
correctly joined current GDC files cannot silently be labelled an exact
reproduction of the original expression input. A harmonised-data adaptation
would need an explicitly recorded protocol distinction and review. The
[AWS registry](https://registry.opendata.aws/organoid-pancreatic/) separately
identifies GDC as the source of truth and links NIH data-sharing terms; open
access is not a replacement for recording the applicable terms.

## Bounded next assignment

Prepare a blinded **development provenance manifest** before retrieving values:
freeze current file UUID/version/checksum metadata, recover original RSEM input
provenance if publicly available, and reconcile exact culture/donor aliases
against the accepted S4 identifier inventory without reading AUC magnitudes.
Retain all unmatched and repeated-donor counts. Distinguish normal, ductal,
nonductal and repeated-site/timepoint records. Keep detailed identifiers outside
Git and publish aggregate attrition only. Check the blinded donor/culture
inventory against intended external cohorts before freezing membership; a
different sample label or paper is not evidence of donor independence. The
paper's 44 PDAC RNA cultures plus 11 normal cultures do not by themselves prove
which of the 55 current files have matched gemcitabine screening records.

Then resolve S8 and author scoring code or parameters, identify one defensible
published development target, and commit the method, sample set, exclusions and
tolerance before outcome analysis. If the original reference cannot be recovered,
record literal reproduction as unavailable; do not substitute a convenient
within-cohort z-score, current STAR counts, a fitted weighting scheme, or a
123-gene score. Development reconstruction and any future external validation
remain separate gates. This note provides no biological or therapeutic evidence.

## Search and negative results

Queries and retrieval identities are in the source receipt; the
[command receipt](evidence/pcr001-scoring-20261129/commands.md) records the
metadata-only requests and local extraction procedure. A search found
[`adeschen/SignatureHeatmap`](https://github.com/adeschen/SignatureHeatmap/blob/cdc1a3dac6c0ad7d983cee1e6822bdb0dec44e46/README.md)
at commit `cdc1a3dac6c0ad7d983cee1e6822bdb0dec44e46`, README blob
`fb284553f0abf403fb9c9ba7d8c27bf5b63871c0`. Its documented bundled lists concern
basal/classical classification, so that README does not establish the original
GEM implementation. No package was installed or author contacted. PMC's
direct HTTP response was a browser challenge despite HTTP 200; its hash is
retained as a failed retrieval, not paper-content verification. The web reader
did expose the paper's methods. No random seed applies to this metadata-only
work, and the Phase 1 environment was left unchanged.
