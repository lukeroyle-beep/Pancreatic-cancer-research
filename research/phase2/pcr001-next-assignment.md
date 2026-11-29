# PCR-001 qualification handoff — 29 November 2026

Luke explicitly selected “Yes—begin PCR-001 data qualification” during schedule
verification. Two parallel primary-source reviews were completed on merged
PR #5 (`027e79744f01f7fe43f056449c13e5e23d41c55c`). This advances the data and
methods qualification stage; it does not create an executable analysis job or
remove the existing scientific gate.

| Work completed in this session | Evidence and consequence |
|---|---|
| Rechecked Shi GEO accessions and supplementary inventories, related controlled archives and versioned author code | [Expression qualification](pcr001-qualification-2026-11-29-expression.md). No permitted complete matrix for the exact 38 samples and all 130 genes was verified. Additional archive/code leads remain unqualified. |
| Recovered the published feature-selection and scoring description and checked current development-data provenance | [Scoring qualification](pcr001-qualification-2026-11-29-scoring.md). Current open GDC files use STAR Counts; literal reproduction of the original RSEM inputs and exact standardisation still requires reconciliation. |
| Prepared the missing-data specification and development-provenance requirements | The reports define concrete inputs and checks, preserving unknowns and negative results. No contact, access application, score fit or held-out response analysis occurred. |

The earlier 38 eligible external joins, 123/130 feature coverage, seven missing
symbols and 225/130 source-list counts are inherited audited evidence. They
were not recomputed against response workbooks in this session. New findings
are source metadata and methods qualification, not biological effects.

## Next executable qualification, conditional on inputs

Obtain a permitted processed-expression package for the same specimens with all
130 measured genes, exact sample/passage provenance, annotation and processing
versions, release identity and checksum. The expression report contains an
**unsent** request specification. Controlled raw sequencing is not required by
this assignment, and a public article licence does not confer access to it.

Before inspecting a new matrix, commit a bounded, response-blinded qualification
protocol and checker. Its primary endpoint is complete, unique measurement of
all 130 genes for every retained specimen. Retain the prespecified malignant
ductal, baseline and single-agent eligibility criteria, exact identities,
repeated-donor accounting and all unmatched/excluded counts. No gene imputation,
approximate identifier join or silent reduction to 123 genes is acceptable.
This pass would qualify data only; it would not test the drug-response hypothesis.

In parallel, prepare the development manifest from original-version expression
provenance and an identifier-only copy of the accepted S4 inventory. Resolve the
original scoring transformation, standardisation reference, donor grouping and
one published numeric/figure target with a defensible tolerance. Commit those
choices, controls and exclusions before a development outcome analysis. Do not
substitute current harmonised counts or a convenient z-score rule for missing
methods. Preserve development and external donors as separate evidence units.

The current blocker is specific: **no newly qualified complete-expression input
or fully specified development reproduction target is available to enqueue.**
Repeatedly downloading the same filtered matrix or rerunning PCR-005 would not
advance this stage. The 15-minute worker therefore retains its original finite
queue. A later new job needs reviewed source/method provenance and a new versioned
runtime; the existing frozen runtime and completed results stay intact.

No stochastic analysis was performed here; seeds are not applicable. The source
reports retain retrieval commands, source identifiers, versions, exact-response
hashes where obtained, access failures and the limits of the bounded search.
Human scientific review remains required before publication.
