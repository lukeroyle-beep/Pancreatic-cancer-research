# PDAC source review, 29 November 2026

The four scientific gates remain blocked. This bounded follow-up checked primary articles, source declarations and public metadata. It identified the licence declaration for Dilly's original-cohort supplement and confirmed the Driehuis supplement inventory. No linked workbook, held-out response values, donor mapping or expression matrix was opened. No authors were contacted. No experimental or clinical endpoint was evaluated. The completed PCR-005 archive result is documented in the [existing pilot receipt](real-pilot-2026-11-29.md).

## PCR-001 — gemcitabine signature

The Tiriac methods specify STAR 2.5.2b, GENCODE 27, RSEM 1.3.0 and DESeq2 1.14.1. Feature selection uses normalized counts and gene–AUC Spearman correlations. The score ranks mean signature-gene z-scores high to low. Figure 6A's log₂ transformation refers to the AUC annotation. The inspected methods and legends leave the scoring transform, z-score reference, exact development expression–response intersection and numeric control unresolved. Figure S8 remains unverified. The published clinical analyses use distinct cohorts and endpoints. Current GDC STAR Counts do not establish the source RSEM input. [Tiriac author manuscript](https://escholarship.org/uc/item/50b3r2ms) · [Scoring qualification and GDC receipt](pcr001-qualification-2026-11-29-scoring.md)

GSE194249, linked to PRJNA799993, still lists `GSE194249_PDPCOs_FPKM.txt.gz` with TopHat/hg19, Cufflinks and removal of genes below 1 FPKM across all 87 samples. GSE195623 and PRJNA801501 point expression back to GSE194249. No permitted complete matrix for the exact 38 eligible Shi specimens was verified. The accepted result remains 123/130, with CENPX, CNOT9, ESS2, MAIP1, NSD2, RCC1L and SELENOI missing. The reported 15,819 protein-coding genes and the audited 15,609 distinct symbols still require reconciliation. A later blinded input check must verify file-level terms and checksum, exact sample and baseline passage mapping, donor disjointness, annotation and unique measured coverage of all 130 genes. [GSE194249](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE194249) · [GSE195623](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE195623) · [PRJNA801501](https://www.ncbi.nlm.nih.gov/bioproject/801501) · [Expression qualification](pcr001-qualification-2026-11-29-expression.md)

## PCR-002 — independent measured dependency

Retain the accepted Sanger ceiling of four paired pancreatic donors, one explicitly ductal. The other 18 expression-only models cannot supply a measured knockout effect. The Broad next-generation deposit and Sanger screen are already known. Guo's perturbation validation uses cell lines for CDS2, with separate organoid experiments on other targets. A separate study reports three selected PDAC organoids assayed for USP15 and deposits mouse RNA-seq as GSE220556. The expression and perturbation records therefore do not provide an additional, adequate cohort for the locked CDS1–CDS2 endpoint. Require measured baseline CDS1 and measured CDS2 knockout fitness, adjudicated PDAC histology, screen quality and exact donor equivalence across sources before setting a confirmatory precision objective. [Accepted feasibility audit](../../datasets/feasibility.md) · [Broad source](https://doi.org/10.1038/s41586-026-10843-7) · [Sanger source](https://doi.org/10.1038/s41586-026-10830-y) · [Guo source](https://doi.org/10.1016/j.celrep.2025.116191) · [USP15 source](https://doi.org/10.1038/s41467-024-49450-3)

## PCR-003 — inhibitor-specific resistance marker

AACR Figshare article `32699721`, version `1`, DOI `10.1158/2159-8290.32699721`, identifies itself as a supplement to Dilly's DOI `10.1158/2159-8290.CD-24-0177`. It declares CC BY 4.0 and lists file `65619009`, `cd-24-0177_supplemental_table_1_suppst1.xlsx`, 19,979 bytes, with provider MD5 `1e64a9785233ad0bd9ce57b52699a455`. NLM independently displays the same deposit identity and licence. The MD5 was read from metadata. A secondary index lists the same title under DOI `10.1158/2159-8290.32699694`, whose publisher identity and byte equivalence remain unverified. Keep this as an unresolved lead. The published Table 2 DOI `10.1158/2159-8290.27435441` is a pooled cross-study table, so it is excluded from the discovery baseline as an independent cohort. [AACR Table 1 deposit](https://aacr.figshare.com/articles/dataset/Supplemental_Table_1_from_Mechanisms_of_Resistance_to_Oncogenic_KRAS_Inhibition_in_Pancreatic_Cancer/32699721) · [Table 1 API metadata](https://api.figshare.com/v2/articles/32699721/versions/1) · [NLM Table 1 record](https://datasetcatalog.nlm.nih.gov/dataset?q=0003078681) · [NLM Table 2 record](https://datasetcatalog.nlm.nih.gov/dataset?q=0001224594)

The original report describes 22 PDAC pairs across two inhibitors. Among eight adagrasib cases, seven is the maximum acquired-resistance denominator before assay exclusions. The adagrasib subgroup used Resolution ctDx FIRST or an MD Anderson custom panel. FDA P210040 describes the marketed assay's KRAS G12C and selected EGFR reporting and performance. It provides no basis to assign H95 mutation coverage or sensitivity at either study timepoint. Pair eligibility requires verified baseline and progression draws, monotherapy and prior exposure, acquired progression, assay version, per-timepoint locus evaluability and detection limits, and independent donor provenance. Missing evaluability stays unknown. For planning, even a hypothetical zero in seven evaluable pairs would give a two-sided 95% Clopper–Pearson upper bound of 40.96%, calculated as `1 - 0.025^(1/7)`. This is a precision illustration. NCT05634525 was withdrawn with zero enrollment. The larger KRYSTAL-1 publication uses the same trial and does not establish additional independent baseline/progression pairs. [Dilly cohort and methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC11528210/) · [FDA assay dossier](https://www.accessdata.fda.gov/cdrh_docs/pdf21/P210040B.pdf) · [Withdrawn trial](https://clinicaltrials.gov/study/NCT05634525) · [KRYSTAL-1 publication](https://doi.org/10.1200/JCO.23.00434)

## PCR-004 — fixed-anchor drug combinations

PMC6936689 lists these attachments. The first data supplement is cited for genomic characterization and the second for combination biomarker analysis. Neither role establishes that a file contains well-level combination and control measurements. [PMC supplement inventory](https://pmc.ncbi.nlm.nih.gov/articles/PMC6936689) · [Publisher article](https://www.pnas.org/doi/10.1073/pnas.1911273116)

| Attachment | Listed size | Evidenced role |
| --- | ---: | --- |
| `pnas.1911273116.sapp.pdf` | 15.9 MB | Methods appendix and supplementary figures and tables |
| `pnas.1911273116.sd01.xlsx` | 65.6 KB | Genomic characterization |
| `pnas.1911273116.sd02.pdf` | 4.4 MB | Published combination biomarker analysis report |

The main article specifies nine library drugs, two possible anchors and eleven tested pairs. It gives a seven-point half-log library dilution spanning 1,000-fold at a fixed anchor concentration, 72 hours of exposure, an expected-minus-observed fitted AUC contrast, and a positive median delta across biological replicates as the interaction rule. It distinguishes trapezoidal observed-point AUC from model-integrated fitted AUC. The appendix link returned a browser challenge and the publisher file route was unavailable. A PMC BioC probe returned an application-level no-result message, and the Europe PMC index reports `isOpenAccess=N`, `inPMC=Y`, `hasSuppl=Y` and `hasPDF=Y`. The publisher labels the article under the PNAS licence. The assay still needs verified library–anchor pairing, chemical forms, actual concentrations and units, both matched single-agent controls and vehicle, normalization and fit parameters, integration scale and bounds, independent experiment and donor grouping, an eligibility manifest, acceptable measurement rights and a fixed numeric reproduction target. The selected trametinib–gemcitabine pair cannot be inferred from seeing both drug names in the design. [Publisher methods](https://www.pnas.org/doi/10.1073/pnas.1911273116) · [PMC article](https://pmc.ncbi.nlm.nih.gov/articles/PMC6936689/) · [Utrecht deposited article](https://dbc.library.uu.nl/bitstream/handle/1874/439149/driehuis.pdf?isAllowed=y&sequence=1)

## Metadata checks and limits

The bounded [discovery baseline](../../phase2/discovery-baseline.json) records nine explicit sources and four outstanding questions. PCR-005 is tracked as complete with methods metadata monitoring only. Accept a metadata observation only after validating one exact provider record and its expected accession or DOI. Keep raw response SHA-256 separate from a canonical digest over selected stable declarations. Provider claims about a file's bytes are distinct from a locally computed file digest. For an immutable Figshare version, compare article ID, version, exact article DOI, parent-paper relation, licence URL and the file ID, name, byte count and provider checksum. Treat a mismatch, ambiguous identity, HTML challenge or transport failure as a typed unverified observation. A listing or licensed deposit alone does not establish scientific readiness.

The three retained semantic probe responses were inspected on macOS 26.6.2 arm64 with Python 3.14.4. Their UTC receipt times below are temporary-file modification times, and the hashes were recomputed from the retained bytes. No stochastic step was used. The following metadata-only commands describe equivalent retrievals and hash the resulting bytes. [GEO Series](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE194249) · [Europe PMC API documentation](https://europepmc.org/RestfulWebService) · [Figshare API documentation](https://docs.figshare.com/v2/)

| Probe | Receipt UTC | Bytes | Response SHA-256 |
| --- | --- | ---: | --- |
| Europe PMC core, Driehuis DOI | 15:40:24 | 11,793 | `1bbed87c01cbaa0449542e97e3ef10b3bd44e6fbcf4d04e58d4cb35b9685d585` |
| GEO SOFT, GSE194249 study-only | 15:40:24 | 6,004 | `b9c38e5396e288daa2762bb2f6aa89a77ce873b249c0582b3396cecf2176299a` |
| Figshare JSON, Dilly Table 1 v1 | 15:41:30 | 15,456 | `c2a50c4cb51b7f7717e62f3494546bb02163602ca3b84085b08a1094705d2cbf` |

```sh
curl --fail --max-time 20 --max-filesize 250000 --get \
  'https://www.ebi.ac.uk/EuropePMC/webservices/rest/search' \
  --data-urlencode 'query=DOI:10.1073/pnas.1911273116' \
  --data 'resultType=core' --data 'format=json' --output driehuis-metadata.json
curl --fail --max-time 20 --max-filesize 50000 \
  'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE194249&targ=self&form=text&view=brief' \
  --output shi-series.soft
curl --fail --max-time 20 --max-filesize 250000 \
  'https://api.figshare.com/v2/articles/32699721/versions/1' \
  --output dilly-table-1-metadata.json
shasum -a 256 driehuis-metadata.json shi-series.soft dilly-table-1-metadata.json
```

The bounded web review also queried `GSE194249 FPKM processed expression`, `CDS1 CDS2 organoid PDAC independent measured dependencies`, `RESOLUTION ctDx FIRST KRAS H95 FDA`, `Supplemental Table 1 Mechanisms of Resistance Figshare`, and the exact `pnas.1911273116.sapp.pdf` locator. It checked sources surfaced by those queries and their direct primary links. The PMC instance attachment, PNAS file route, and Europe PMC full-text and BioStudies supplement routes did not yield the appendix in the web reader. These observations define the present acquisition gaps. Human scientific review remains required before publication.

## Europe PMC literature search pilot

The first standing pilot retrieved all nine known-source metadata records. All ten Europe PMC literature queries returned HTTP 503 with `sort=FIRST_IDATE desc`. Four bounded control requests isolated the problem to that sort form for the tested search. The original request timed out within 12 seconds. The same PCR-001 filter, date window, `idlist` output, page size and cursor returned 245 hits, 10 IDs and a continuation cursor both with default sorting and with `sort=FIRST_IDATE_D desc`. The official field inventory listed both field names. The successor keeps `FIRST_IDATE` for date filtering and uses the verified `FIRST_IDATE_D desc` sort. These checks cover one bounded query and establish neither full index coverage nor scientific suitability. [Diagnostic receipt](evidence/standing-20261129/search-sort-diagnosis.json) · [Europe PMC REST documentation](https://dev.europepmc.org/RestfulWebService)
