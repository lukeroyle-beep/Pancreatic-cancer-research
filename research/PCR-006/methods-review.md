# PCR-006 independent protocol-methods review

Initial review 2026-12-03 17:28 UTC; final scope-qualified recheck 17:34 UTC. Reviewer context: `/root/public_methods`.
Protocol author context: `/root`. Verdict: **no remaining source-fidelity or
selection/access-order contradiction identified in the reviewed proposed protocol;
clinical scientific approval remains outstanding**.

Scope: independent review of the root-authored scientific README against the
public methods and metadata observations available during this task. This review
covers candidate-cohort fidelity, assay interpretation, selection independence,
access staging and the stated scientific gates. It does not validate the analysis
implementation, mathematical verifier, runtime integration or precision numbers.
Those require their separate review receipts.

The reviewer authored `public-methods.md`, `provenance-access.json` and
`prior-knowledge.md`. Their inventory/rights checks here are **self-checks**, not
independent source requalification. No claim of a second independently retrieved
clinical source, independent clinical dataset replication or human scientific
review is made. No additional outcomes were read during this review.

## Findings and reconciliation

1. The earlier assertion that no outcome could influence eligibility contradicted
   the published response/PFS criterion and the proposed baseline-negative rule.
   Repaired: no progression amplification call may influence pair selection,
   rule design or exclusions; published clinical eligibility is applied through
   predefined custodian flags, and baseline negativity only through the frozen
   rule after approved call release.
2. The earlier demand for a final denominator audit before either amplification
   call was released was not achievable. Repaired: masked candidate/identity/
   assay audit and prospective precision precede release; final baseline-negative,
   evaluable denominator reconciliation follows approved release under frozen
   rules and independent review.
3. The protocol now explicitly leaves the mapping between assay-reported calls
   and the publication's OncoKB-based oncogenic annotation unresolved. It makes
   no claim to reproduce the published classification until scientific
   adjudication establishes equivalence.
4. A prose inventory previously named an unverified final source ZIP as Extended
   Data Fig. 10. Repaired: thirteen named figure-data ZIP labels plus one
   unlabeled statistical-source-data ZIP; per-URL label mapping remains
   unasserted. The manifest lists only the 17 observed URLs and file extensions.

The current scientific plan preserves the 160–300 mg candidate cohort and
published acquired-resistance eligibility while making its additional assay
requirements and all-administered-dose restriction explicit proposals needing
human approval. The lower-dose group, other drugs/publications and preclinical
models do not enter the primary estimate. The positive, negative, baseline-positive,
eligibility-unknown and outcome-unknown distinctions are explicit. No raw copy
number threshold, mutant-allele inference, biological absence claim, causal
claim, efficacy endpoint, survival model or dose-effect test is adopted.

Identity uncertainty withholds the primary estimate and participant-based bounds.
Repeated sample selection is outcome-blind; no repeat is chosen because it is
more positive or more sensitive. Confidence intervals and missingness scenarios
are conditional descriptions rather than evidence of a general-population rate
or therapeutic effect.

## Final protocol recheck

The frozen README now additionally requires unchanged exposure and no intervening
therapy between documented progression and a later EOT draw, certified by a
source-linked custodian attestation. An unknown/changed interval is outcome
unknown in this conservative prototype rather than silently equated with the
progression measurement. This is an explicit proposed restriction, not a claim
about the publication's original handling of dose changes.

Patients with confirmed selected-baseline amplification remain outside both
missingness sensitivity risk sets even when other eligibility fields are unknown.
Baseline negativity is explicitly relative to the prespecified selected
pretreatment sample. Synthetic earlier positive calls exercise selection
invariance only. Any future clinical history flag requires separately approved
permitted inputs and does not expand the current proposed two-call release. The
previous wording ambiguity between historical-call disclosure and the restricted
release has been reconciled. These changes introduce no new endpoint, threshold
or outcome-driven sample choice. No new source or patient-data retrieval occurred.

## Rights and evidence limitations retained

Article CC BY 4.0 terms are not represented as permission for every supplementary
file or clinical reuse. The named primary sharing policy remains unread (HTTP
403), requested trial-registry IPD fields were absent rather than negative, and
clinical source schemas, checksums, versions, sample sensitivity and rights remain
unverified. Public aggregate knowledge and incidental article-rendered patient
examples are disclosed; the task is not represented as blinded to all public
patient examples. No outcome-bearing supplementary file was opened or downloaded.

The original 636-byte selected-field registry response was hashed in memory but
not retained. Its response hash is a recorded observation, not an independently
reproducible retained-file checksum. The manifest says this explicitly. No
network reacquisition was performed to fill that limitation.

## Exact reviewed artifacts

Hashes are SHA-256 over the UTF-8 file bytes at review time. Changes to the README
or supporting artifacts require a new review or an explicit scope-qualified
follow-up; this receipt does not silently cover later revisions.

| Artifact | SHA-256 |
|---|---|
| `README.md` | `4deb2adb3c820e16d2d1028a785aeac665f6898139101d2192458d5f60643e94` |
| `public-methods.md` | `1f4f827b8d30eab0aca3a241c9581a1461a75ffa6865cc9f5615d75959fa2b79` |
| `provenance-access.json` | `0f079991dfc0f404e10bd212f3fcf237267a0c0bad75bc7e1e4c57f9a1f2c3e3` |
| `prior-knowledge.md` | `0dc4f3324af35710cc3a97a279177317068f2c0f732bd02c77b55adf6c04a6b4` |

Human approval must still freeze the scientific protocol, permitted inputs,
assay interpretation, precision justification and bounded execution authority.
Controlled extraction, external contact, spending and publication retain their
separate gates. This review neither authorizes patient acquisition/execution nor
permits publication or merging.
