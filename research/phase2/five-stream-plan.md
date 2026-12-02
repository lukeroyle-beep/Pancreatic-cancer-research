# Five-stream plan, revision 1

**Current handoff:** see the [2 December scientific milestone](milestone-2026-12-02.md)
for the latest evidence, input priorities and installed-worker status. This
revision-1 plan predates the retained successful archive pilot and standing
worker activation; its launchd and acquisition status statements are historical.

Effective 29 November 2026. This plan implements the existing four scientific
gates in [research/README.md](../README.md). The user released the model-usage
reserve blocker for implementation; that does not release real research jobs.
Fixture operation is permitted, real acquisition/analysis remains queued, and
launchd must remain inactive. Calendar time alone does not demonstrate a live
model balance or constitute a passed research pilot.

| Stream | Scientific gate | Work in this phase | Next real assignment | Stop condition |
|---|---|---|---|---|
| PCR-001 | Full original score blocked by seven missing genes; normalisation/reference reconstruction unresolved | Source-metadata audit and retained count/provenance receipt; fixtures only for execution | Recover permitted complete expression for the same 38; independently verify blinded metadata; lock and reproduce a development-only target | Missing genes/rights, ambiguous donors/normalisation, failed controls; reduced score needs Luke |
| PCR-002 | Independent measured confirmation blocked | Reuse accepted four-donor feasibility receipt; maintain overlap register; no repeat compute | Identify adequate donor-disjoint PDAC cohort with CDS1 expression and CDS2 measurements | Overlap/unknown histology, predictions replacing measurements, inadequate precision |
| PCR-003 | Candidate source/cohort pair found; assay evaluability and independent provenance not yet qualified | Read primary methods for adagrasib H95D/Q/R and original PDAC paired cohort | Qualify original-cohort supplement, exposure, assay limits and pairing | Mixed inhibitor/allele, missing baseline/progression, unverified rights or insufficient precision |
| PCR-004 | Published fixed-anchor combination candidate found; measurement qualification incomplete | Document dose design and remaining identity/control/replicate/model blockers | Qualify Driehuis pair and lock exact published delta-fitted-AUC reproduction | Only single agents, missing controls/replicates/doses or undefined interaction model |
| PCR-005 | Archived synthetic-table replication may proceed only after protocol lock and operational release | Protocol, independent readers and fixtures; no new sequence design | Verify archive hashes/counts; reproduce paired success table and locked sensitivities | Hash/metadata mismatch, ambiguous endpoint/censoring, reader disagreement |

PCR-001 and PCR-005 have first claim on the single active PDAC compute slot.
Blocked jobs do not hold slots or cause retry loops. At most two combined
research cores may be active across PDAC and A398769; numerical libraries remain
single-threaded. If a compatible shared runner cannot be verified, PDAC must
defer while other research is active. Source reviews and unresolved decisions
are recorded in [scientific gates](scientific-gates.md); the
[overlap register](overlap-register.tsv) separates donors, models, experiments
and reused publications.

No original discovery or held-out response testing is authorised by a passing
fixture test or a reproduced published summary. A real pilot requires operational
release, healthy household services, available resources and independent
verification. Only after those checks may a user-level worker be registered.
The unattended worker makes zero model calls and incurs no additional spend.
