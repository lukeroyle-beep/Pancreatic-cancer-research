# PANC-1 repeat-classification eligibility — 12 December 2026

**Decision: GO for methods/metadata qualification and a prospective protocol; NO-GO for numerical dispatch now.** The smallest unresolved input question is whether an identified, permitted file contains two separately labelled, unaveraged gamma measurements for every eligible training-pair identity, with enough provenance to distinguish repeat measurements from duplicated exports. This is a proposed **within-screen classification-repeatability** question. It is not the existing Driehuis fixed-anchor fitted-AUC reproduction, independent biological replication, or a test of treatment efficacy.

The read boundary was article methods, published aggregate benchmark/captions, repository README/licence and file inventories. No CSV, workbook, archive, notebook, supplement table, human-record dataset or outcome-bearing source file was downloaded or opened. No response calculation, classification count, statistical analysis, model fitting, contact or wet-lab work occurred. Article-search results exposed published aggregate findings; these are prior evidence, not unseen validation outcomes.

## Primary evidence and exact locators

The primary source is Pourmousa et al., [Nature Communications 16:4020 (2025)](https://doi.org/10.1038/s41467-025-56818-6), published 29 April; [PMC12041571](https://pmc.ncbi.nlm.nih.gov/articles/PMC12041571/) mirrors the article. NCATS performed the assays; the corresponding investigator is Alexey V. Zakharov.

| Locator | Decisive published fact |
|---|---|
| Methods, assay paragraphs; PDF p.7 | PANC-1; 32 activity-selected compounds; 496 pairs; duplicate 10×10 blocks, nine 1:2 dilutions; compound-specific concentration ranges centred approximately on IC50; 72-hour CellTiter-Glo. |
| Same assay paragraph | Each 1536-well combination plate includes DMSO and bortezomib controls. |
| Results, Data overview; Fig.2b, PDF p.4 | Duplicate gamma Pearson correlation is 0.83; training uses mean gamma. |
| Methods, Synergy quantification | Gamma was preferred over beta/Excess HSA for duplicate stability; the threshold cites Mathews Griner et al. (2014), reference32. |
| Fig.3b caption | Synergy: gamma <0.95; non-synergy: gamma ≥0.95. |
| Data/Code availability, PDF p.9 | Modelling dataset and scripts: ncats/PANC1; paper supplies Source Data. |
| Copyright/licence; PDF p.11 | Article CC BY4.0, with third-party exceptions; code statement specifies MIT. |

These are source statements, not an independent reproduction. In particular, 0.83 does not determine the number of pairs whose labels cross 0.95. Fig.3b resolves the equality boundary left less explicit by narrative wording.

## Custody, versions and file rights

[Zenodo record14230973](https://zenodo.org/records/14230973), published 27 November2024, describes modelling data/scripts, versionv1, creators Pourmousa and Jain at NCATS, and declares CC BY4.0. Its one listed archive is `ncats/PANC1-v1.zip`, 2.3GB, provider MD5 `9c01bf74d24c47cde8afab5386193d16`; it was not fetched. The record links [ncats/PANC1 tagv1](https://github.com/ncats/PANC1/tree/v1). The tag resolves to commit `8b65cb028e1b57b5f440ae0d5e4a93b49e7d3559`, whose actual Git tree is `2cd8238ebb4e2507214b43c301e19327d2a18d8b`.

The [complete pinned tree](https://api.github.com/repos/ncats/PANC1/git/trees/2cd8238ebb4e2507214b43c301e19327d2a18d8b?recursive=1) has 123 entries and `truncated=false`. It lists `NCATS/9191/` and `NCATS/9197/`, each with `calc.csv`, `metadata.csv`, `metadata_smiles.csv` and `responses.csv`; also `datasets/Training_set.csv`. Names and sizes are retrieval leads, not evidence that the two directories are the two training repeats. The [pinned README](https://github.com/ncats/PANC1/blob/8b65cb028e1b57b5f440ae0d5e4a93b49e7d3559/README.md) supplies no repeat map. Its [MIT licence](https://github.com/ncats/PANC1/blob/8b65cb028e1b57b5f440ae0d5e4a93b49e7d3559/LICENSE) addresses software/documentation.

The current main ref observed on 12 December resolves to `4b99e6598cef84555535f19b0b0e33cbab882a77`; its complete inventory has 125 entries. Relative to v1 it adds a security policy and an MIT prediction ZIP entry and changes README; the candidate NCATS records and training-file Git blobs are unchanged. No current-main data body was read. The article's attachment inventory identifies `41467_2025_56818_MOESM4_ESM.xlsx` as Source Data (171.4KB); its bytes, sheets, fields and local hash remain uninspected.

Existing public rights statements are positive evidence, not a finding that permission is absent. A selected input still needs a recorded link between its exact version/member and the applicable grant, including any credit-line exception. The Zenodo grant should not silently replace the software's MIT terms, nor should the code statement alone adjudicate a separate publisher workbook. No licence decision or redistribution of source material is made here.

## Scientific eligibility: separate decisions

| Proposed activity | Current verdict | First missing evidence / reopening condition |
|---|---|---|
| Metadata and methods review; fixture-only protocol preparation | GO | Current scope authorises this work. |
| Reproduce the published duplicate-correlation benchmark | NO-GO now | Pin the exact Fig.2b input, unaveraged repeat pairing and permissible use; prospectively lock parser, missingness and rounding tolerance before access. The benchmark is already published and cannot establish novelty. |
| Descriptive repeat-classification agreement within the original training panel | NO-GO now; credible candidate | Identify a lawful exact input containing both repeat scores and stable compound-pair keys. Document what constitutes each repeat and how training records differ from validation/prediction rows. A data dictionary, provenance manifest or outcome-free schema supplied by the custodian could settle the first blocker. |
| Independent biological or cross-laboratory classification reproducibility | NO-GO | Independently identifiable culture/experiment/laboratory units are not established. Two measurements and three modelling teams do not establish these units. |
| Recalculate gamma from raw wells or substitute another synergy model | NO-GO | Original calculation/version, normalization, matched controls, dose-grid mapping, fit/QC exclusions and model identity are unqualified. This is a separate method and input decision. |

Biological independence is **not** a prerequisite for a clearly labelled descriptive technical-repeatability calculation; it is a prerequisite for claims about independent biological reproducibility. The current input blocker must not be inflated into a demand for new experiments.

For a subsequent reviewed protocol, use the combination identity within this one assay as the pairing key and retain the two measurements separately. Do not classify the mean and call that repeat agreement. A score-only agreement check can assess stability of supplied scores; it cannot establish that the upstream gamma calculation or matched controls were correct.

The first metadata inspection should establish training/validation roles for 9191 and 9197 without relying on their numeric names; column roles and identifier uniqueness; repeat/run/plate/block/well keys; compound/dose orientation and units; whether controls, single-agent curves or normalizers are shared; and exclusions already applied. Neither an inventory nor a README proves these properties. Keep unidentifiable pairing, partial pairs, conflicting duplicates and nonfinite values as explicit failures, not arbitrary repairs.

Controls shared within a plate can correlate errors across pairs or repeats. The dependency unit is therefore unknown until its mapping is established. Do not treat all pairs as independent experimental replicates for uncertainty estimates. Keep the complete prespecified eligible training panel; a file containing only selected synergistic hits is unsuitable for an unbiased panel-wide disagreement denominator. Preserve the distinction between original activity selection and later model-nominated validation combinations.

## Novelty and selection assessment

The source already addresses repeat stability and selects its main metric using those repeats. That creates an endpoint-selection issue for any claim that this same panel independently demonstrates gamma's superiority. Fixing gamma and 0.95 for a reproduction is defensible; selecting a new metric or threshold after examining disagreement is a changed analysis. The inherited lymphoma-study threshold is a published convention here, not an independently calibrated PDAC clinical decision threshold. Its original formula/implementation has not been recovered in this bounded review and is unnecessary only for the narrow supplied-score classification question.

Searches on 12 December included:
- `"PANC-1" "496" "reproducibility" gamma classification`
- `"s41467-025-56818-6" discordance repeat classification`
- `"PANC1" "14230973" replicate gamma`
- `"PANC-1" "synergy" "classification" "replicate" reproducibility`
- `"drug combination" "repeat" "classification" "reproducibility" synergy`
- `"AI-driven discovery" "agreement" "gamma" pancreatic`

The bounded results recovered this article/preprint and [Jaaks et al.2022](https://doi.org/10.1038/s41586-022-04437-2), whose article has a dedicated reproducibility section. They do not support a claim that threshold agreement is a new general method. No distinct PANC-1 repeat-confusion report was identified in these results, but supplementary tables and outcome-bearing notebooks were deliberately unopened. Thus **novelty remains unknown**, not established by a search negative or by correlation alone. A prior report of the same paired classifications would convert this question to a reproduction; an eligible pair-level input plus an independently checked unreported estimand could support a bounded original descriptive analysis after review.

## Gate and reproducibility record

The current [standing mandate](../../phase2/standing-mandate.md) permits routine source review; [scientific gates](../../phase2/scientific-gates.md) retain the Driehuis estimand and reserve changed questions/methods and new numerical actions. This document proposes a separately named candidate; it does not silently replace that estimand, authorise outcome access, install a worker protocol or claim a biological result.

[Metadata receipt](panc1-metadata.json) retains primary locators, exact repository versions, selected file inventory and unopened-input status. Deterministic Mac work was local policy reading, source-inventory comparison and metadata hashing; no Snakemake scientific job ran. No seed applies. Remaining authorised work can qualify outcome-free documentation and prepare synthetic boundary/pairing controls; numerical eligibility changes only when the above input/provenance conditions and the standing scientific review gate are satisfied.

Independent cross-review on 12 December rechecked the primary article statements, tag-to-commit-to-tree identity, all nine candidate NCATS/training blob identities and sizes, current-tree changes, README/licence scope and Zenodo declaration. It found no blocking factual issue and confirmed that technical repeatability must not be confused with independent biological replication. The reviewer opened no outcome-bearing data, notebook or ZIP body. This verifies the source qualification, not the unavailable paired outcomes or numerical eligibility.
