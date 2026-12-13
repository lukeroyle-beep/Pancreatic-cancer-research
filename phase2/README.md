# PDAC Phase 2 local workflow

> **13 December 2026 hold.** Keep the Mac worker and evening review paused.
> Treat local launch, reporting and rollback instructions below as historical.
> Follow the [off-host engineering handoff](../offhost/README.md).

The versioned standing successor is documented in the
[standing mandate](../research/phase2/standing-mandate.md) and
[operator runbook](../research/phase2/standing-runbook.md). Its installation and
real scheduled evidence are reported separately; the following describes the
preserved finite predecessor.

Historical operation on 29 November 2026 — Luke released the real-work pause after
PR #4 merged. The [real PCR-005 pilot](../research/phase2/real-pilot-2026-11-29.md)
passed; the 900-second user LaunchAgent is registered. The finite queue is now
idle with PCR-005 verified and PCR-001–004 blocked. Registration and manual
dispatch are verified. After Luke resolved the macOS Documents-access prompt,
a [natural timer invocation](../research/phase2/schedule-verification-2026-11-29.md)
completed with exit code 0. It added no research attempt: the queue has no
eligible analysis. Interactive [PCR-001 qualification](../research/phase2/pcr001-next-assignment.md)
has progressed, but has not supplied an executable replacement job.

This worker executes only the approved archived RNA replication and synthetic
software controls. The other four streams are registered with explicit scientific
blockers. It never trains a score, reads held-out drug responses, designs RNA,
calls a model, invokes Qwen/Ollama, edits its code, or creates new assignments.
There are no additional dependencies or paid services.

Read the [five-stream plan](../research/phase2/five-stream-plan.md),
[source audit](../research/phase2/scientific-gates.md),
[RNA protocol](../research/phase2/pcr005-protocol.md) and
[runbook](../research/phase2/runbook.md).

The original test command below is historical. Use the scoped engineering commands in the [handoff](../offhost/README.md).

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B -m pytest phase2/tests -q -p no:cacheprovider
```

The tests use invented outcomes and mocked health probes. The separately retained
fixture batch uses the actual host probes, Python, SQLite and Snakemake
`--cores 2 --scheduler greedy`. Exactly one rule has one compute thread; all
numerical-library thread limits are 1. A fixture pass is not a research result
or permission to activate scheduling.

`control.py --root ABSOLUTE_PATH init --mode real` creates a separate, paused
runtime with a frozen code snapshot, source/protocol/environment hashes and all
five ledger entries. It never downloads inputs or registers launchd. Runtime
directories must be new. Operate through the generated `control` command;
editable-checkout CLI calls redirect to the frozen snapshot. Do not edit a
snapshot or database to change a gate. A reviewed method change requires a new
versioned runtime; preserve prior evidence.

## Evidence-driven review stage

The [review-stage design](../research/phase2/automated-review-stage.md) describes bounded evidence packets, cited planning proposals and permitted metadata admission. [Approved policy v2](../research/phase2/review-policy-v2.md) removes the subscription reserve and permits separately commissioned subscription-only reviews with no credit use. A fresh installation remains held until its exact transport checks and single real pilot pass. `review-commission --authorization TEXT` consumes the pilot; `review-activate --authorization TEXT` activates only its successful unchanged proposal; `review-hold --reason TEXT` durably holds the review lane. Scientific approval remains separate.
