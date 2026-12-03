# PCR-006 independent implementation and preparation review

Verdict: **ready for draft review only; no remaining must-fix found in the reviewed preparation bytes.** Human scientific approval, patient acquisition/execution, publication and merging remain disabled or unauthorized.

Reviewer context: `/root/independent_verifier`, separate from the protocol author `/root` and primary implementation author `/root/synthetic_implementation`. The exact reviewed artifacts, including the protocol, eligibility dictionary/schema, source manifest, prior-exposure log, implementation, fixtures, full environment lock and validation receipts, are bound by SHA-256 in `independent-review.json`. The base is `a5d5281c7641055ff3c78546e6557311893dccdf`; the delivery commit must preserve those bytes. This is an engineering and protocol-consistency review, not human scientific approval.

## Independent numerical check

The reviewer implemented regularized incomplete-beta CDF inversion with existing mpmath 1.3.0 before inspecting the primary binomial-tail code. The final code-bound receipt agrees for every possible count at n=1,…,44 (1,034 cases), plus five boundary/central n=500 stress cases. Maximum absolute difference is 1.11e-16 against a 1e-12 tolerance. Zero denominators remain undefined; analytic boundary cases, 1/10, 5/10 and the externally published NIST 20/25 example are checked. No clinical measurements, random numbers or new dependencies were used.

The 1,798-row precision grid enumerates counts, not outcomes. At the 44-candidate ceiling the maximum total interval width is 30.88 percentage points; even zero events leaves an 8.04% upper limit. The report supports only a coarse conditional description of the selected evaluable cohort. It does not certify n=44, justify a population-incidence or absence claim, or permit pooling. Human precision acceptance remains open.

The reviewer authored the verifier and precision report. Their arithmetic is independently implemented relative to the primary kernel; this is not a claim that the reviewer's own code received a separate independent authorship review. The primary software and root-authored protocol were reviewed in this separate context.

## Review findings repaired and checked

- Aliases equal to another primary participant ID, and specimen IDs assigned across participants, now withhold all affected identities. Independent identity uncertainty suppresses point estimates, intervals and participant bounds; unresolved labels are not counted as proven patients.
- Baseline-positive observations remain visible when other eligibility is unknown. Only a confirmed prespecified selected baseline, supported by reviewed timing and assay evaluability, removes a case from the outer missingness risk set. Progression-only missing dates, ties or conflicts cannot erase that confirmed baseline status. Older unused positive calls do not alter the sampling rule and are synthetic invariance controls only.
- Unknown specimen dates/linkage cannot silently remove a repeat that might change selection. Malformed dates/types fail validation. Exact duplicates, conflicting duplicates, repeated samples, missing sensitivity and assay failures have distinct handling.
- Dose histories require complete documented segments or explicit interruptions. A later EOT draw also requires source-linked unchanged-exposure/no-new-treatment attestation. These are stated stricter protocol proposals, not assertions about the paper's original handling.
- Validation captures source bytes before execution, checks their stability, and hashes protocol/metadata/precision artifacts. The approved environment and full package versions are pinned; the clinical entrypoint refuses and there is no input-path, activation or scheduling route.

An independent rerun of the isolated suite passed **82 tests in 0.38 seconds**. The reviewer rechecked all 18 hashes in the final `validation-evidence.json`, both primary/verifier hashes, the unchanged baseline scope and the additive registry prefix. The final bounded resource receipt reports a peak child RSS of about 43.11 MB and a longest command of 12.293 seconds, under the stated preparation limits. No clinical resource or production health conclusion follows.

## Remaining limitations and gates

The broad pre-existing `phase2/tests` suite is **not certified passed**. The bounded diagnostic stopped after 250 passes and 13 subtests because the sandbox denied Snakemake's normal macOS cache creation; an earlier run ended with exit 143 without a complete summary. These are recorded in `regression-limitations.json`, and the review does not convert partial validation into a full-suite pass. All 539 pre-existing files other than the additive document registry were verified unchanged; no installed runtime, scheduler, queue, custody or hold was modified.

Source qualification cannot establish clinical identity/overlap, actual eligible n, exact amplification-specific panel/caller versions, sensitivity/QC, source schemas, file-level rights or controlled extraction. The linked primary sharing statement was inaccessible. Unknowns and declared-but-unverified checksum status are retained rather than inferred. The source agent's public-methods artifacts were read as evidence; this reviewer did not reopen clinical sources or obtain an independent clinical dataset. The separate `methods-review.md` states its own authorship and scope limits.

The initial public-article rendering incidentally exposed patient examples while locating methods. The exposure log records this deviation without copying those measurements or identifiers. No outcome-bearing supplement or held-out dataset was accessed, and no claim of complete patient-level blinding is made. Human review must consider that exposure and the distinction between a known published aggregate finding and this stricter proposed reanalysis.

Before any future patient acquisition or execution, a human must freeze the protocol, exact permitted inputs, amplification rules, masked extraction/mapping, precision justification and bounded authority. External contact, controlled access, spending and publication retain their existing gates. PCR-003 and every operational/scientific hold remain preserved. Leave the PR draft and unmerged.
