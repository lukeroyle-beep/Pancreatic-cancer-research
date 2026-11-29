# PDAC Phase 2 local workflow

This worker executes only the approved archived RNA replication and synthetic
software controls. The other four streams are registered with explicit scientific
blockers. It never trains a score, reads held-out drug responses, designs RNA,
calls a model, invokes Qwen/Ollama, edits its code, or creates new assignments.
There are no additional dependencies or paid services.

Read the [five-stream plan](../research/phase2/five-stream-plan.md),
[source audit](../research/phase2/scientific-gates.md),
[RNA protocol](../research/phase2/pcr005-protocol.md) and
[runbook](../research/phase2/runbook.md).

Use the preserved Phase 1 environment:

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
