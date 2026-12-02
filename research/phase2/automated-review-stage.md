# Automated research review stage, version 1

This describes the PR #13 implementation and its original blocked release.
[Policy v2](review-policy-v2.md) now authorizes a commissioned production path
without a subscription reserve. The evidence, action and scientific boundaries
below remain; its unconditional transport block and historical activation status
are superseded by the new policy and separately recorded commissioning outcome.

The worker can now prepare a bounded review when evidence changes, accept a cited
research-planning proposal, preserve its synthesis and unresolved decisions, and
submit one selected existing metadata assignment through the normal admission
path. Production reasoning is **not commissioned**: this revision deliberately
refuses model dispatch because the existing subscription reserve, zero-extra-spend,
model/meter identity and complete tool-isolation requirements are unverified.
The implementation is on a research branch; no installed runtime or schedule was
changed. Code and fixture acceptance are separate from autonomous operation.

## What triggers review

The existing single worker remains the scheduler. After independent result
verification and synchronization it builds a semantic evidence snapshot. First
available verified metadata or pinned project findings create the initial request.
Subsequent requests require changed content and at least 24 hours since the prior
request, together with either:

- ten newly selected verified metadata records;
- a changed stream baseline, pinned project finding, negative source event or
  integrity exclusion; or
- seven days since the previous request and changed evidence of some kind.

An unchanged timer tick creates neither a new request nor a model call. The
threshold is an operational batching policy, not a scientific endpoint or a
claim that ten papers are sufficient evidence. The bounded packet may omit older
records; exact omission counts travel with the request. Weekly reporting exposes
the latest synthesis **only when a proposal has actually been received**.

An unattempted request may have its observation and pause binding refreshed after
expiry or a pause/resume, but only after recapturing identical semantic evidence.
Its original packet, identity and binding history remain. A consumed model
attempt, rejected response or accepted plan is never silently retried. Before
acceptance and before admission, the controller recaptures the evidence and
checks its identity, runtime configuration, pause generation and commissioning
hold. An actionable binding expires after 24 hours.

## Evidence and interpretation

`review_packet.py` uses read-only ledger queries and pins catalog, baseline and
project-context bytes. It rechecks job/manifest identity, input/output hashes,
provider retrieval custody and independent metadata-reader agreement. It includes
all five research questions, prior reviewed project findings, verified metadata,
already acquired eligible candidates, negative source events, coverage, retrieval
failures and integrity exclusions. It never opens linked measurement files,
held-out outcomes, new papers or author code.

The initial context is copied from the existing 2 December source reviews with
exact document hashes. These are prior project findings, not new human scientific
approval. The source-document hash records provenance; the packet does not claim
to reread that document. Frozen baseline statements can predate these findings;
the model must report any conflict and retain uncertainty rather than silently
rewrite scientific gates.

The packet is capped at 250,000 bytes, 40 independently verified metadata records
and 40 acquired candidates. Selection rotates across streams, preferring recent
verified records within each stream. It records eligible, selected and omitted
counts, including exclusions for oversized records. A review therefore reasons
about a declared evidence subset. Europe PMC qualification contains identifiers
and declarations, not scientific methods or abstracts. This version supports
**metadata-informed research planning**, not automatic biological validation,
full-text systematic review, effect estimation or clinical interpretation.

The structured response contains a synthesis, exactly one assessment for each
stream, uncertainties and evidence IDs, up to three ranked metadata candidates,
and concrete reserved decision requests. Every proposed admission must cite its
exact candidate evidence. Negative findings and search failures are citable.
The first ranked action is the only one eligible for automatic admission. A
no-action review must explain why. Only PCR-005 may be marked complete within
its already completed scope; no biological stream can be completed by this layer.

The validator rejects unknown/extra fields, duplicate keys, nonfinite JSON,
wrong-stream citations, unregistered candidate identities, contradictory actions,
missing uncertainties, numerical actions and attempts to reopen the RNA archive.
It establishes schema, citation identity and allowed action class. It **cannot
prove that the prose is entailed by its citations**. All narrative remains a
proposal; the stored report explicitly says `scientific_approval: false`.

## Safe instruction of the next task

At the start of the next ordinary cycle, before new discovery, the controller
revalidates an accepted plan and reconstructs the first selected metadata
assignment from the pinned candidate fields. Model output cannot supply a URL,
command, executable, protocol, input hash or arbitrary new dataset. Existing
`admission.admit_assignment` checks the unchanged source-qualification protocol,
provider evidence, prospective lock, completed identities and deduplication.

The two-job queue limit remains. This selects the next **admission**, while
existing frozen job priorities still determine the next **execution**. The review
never deletes a queued task or forces a selected task ahead of an older job.
Scientific question/method changes, original or held-out tests, new numerical
executables, controlled access, contact, spend and publication stay as decision
requests; they never become jobs. Publication requires human scientific review.

A write-ahead `applying` state covers interruption between admission and receipt.
Recovery reconciles the same immutable scientific/job identity; it does not retry
an experiment. Ambiguous I/O errors retain reconciliation state. A confirmed bad
pre-admission plan is invalidated. Optional review faults are included in cycle
receipts and do not prevent unrelated eligible deterministic collection.
Health/operator/commissioning pauses continue to prevent admission and execution.

## Model transport and truthful accounting

The separate app-server adapter implements one ephemeral structured turn with
explicit model, reasoning and tier, no provider fallback, an empty environment,
credential-filtered process environment, bounded bytes/events, five-minute
deadline and process cleanup. It rejects server tool requests, unexpected tool
items, mismatched thread/turn identities and ambiguous output. Protocol tests use
a local fake server over real pipes. They are not Codex reasoning tests.

`production_admission()` currently returns `blocked_capabilities` unconditionally.
No environment variable, runtime JSON boolean, fresh quota reading or interactive
import can assert the missing guarantees. The production entry point checks that
gate before reserving an attempt or launching a subprocess. The later execution
path reserves before dispatch, counts failed/interrupted attempts, allows one
turn per rolling day and three per rolling week, and has no automatic retry.
Enabling it requires a reviewed implementation of verifiable capabilities or an
explicit revised operating policy, followed by separate live validation. The
current release has zero unattended model calls and creates no new model schedule.

`exercise_fixture` operates only in a runtime explicitly marked `fixture` and
counts synthetic attempts separately. `review-import` is an explicit interactive
handoff; it does not assert an unattended call or independent scientific approval.
Importing one review is not evidence of an automated reasoning loop.

## Operator interface after a reviewed installation

The new controls belong to a fresh frozen installation containing the reviewed
policy. They do not retrofit an existing frozen runtime.

```sh
"$PDAC_NEW_CONTROL" review-status
"$PDAC_NEW_CONTROL" review-import --packet-id EXACT_PACKET_SHA256 --response /absolute/proposal.json
```

`review-import` reads at most 24,000 bytes from a regular non-symlink file, takes
the cycle/review exclusions, validates a fresh staged request and stores the
proposal. The next ordinary eligible cycle handles admission. Status and the
weekly digest retain the proposal, origin and concrete reserved decisions.
Evidence and output schemas are under `reviews/<packet-id>/`; accepted proposals
are also stored as `proposal.json`. SQLite retains authoritative lifecycle and
binding/attempt history. No external message or publication is sent.

Do not copy files into a frozen runtime, reset attempts, release a hold, reuse a
consumed commissioning disposition, or add a parallel scheduler to activate this
work. Existing v4 timer startup is separately blocked by macOS Documents access
(PR #12); this source change does not repair or bypass that restriction.

## Acceptance and release

Required engineering evidence is: positive review-to-admission-to-independent
metadata verification, strict invalid-output rejection, duplicate/stale/paused
handling, failure-counted attempt budgets, interrupted admission reconciliation,
all relevant regression tests, and independent code review. A stable copy of the
live v4 ledgers additionally checks real-record packet custody without changing
production state. Exact counts and commands belong in the acceptance receipt.

Autonomous acceptance additionally requires a permitted real model turn, a
validated source-backed proposal, one ordinary allowed admission, and a later
natural cycle with verified receipts. None is inferred from fixtures, a saved
schedule, packet generation, a pull request or an interactive import. Merge and
production activation remain separate from this implementation.
