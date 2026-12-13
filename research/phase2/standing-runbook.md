# Standing successor operator instructions

> **13 December 2026 hold.** Keep the Mac worker and evening review paused.
> Treat local launch, reporting and rollback instructions below as historical.
> Follow the [off-host engineering handoff](../../offhost/README.md).

For the 2 December failed commissioning and its versioned recovery, follow
[the autonomy correction](autonomy-recovery-2026-12-02.md). Preserve the failed
runtime and its marker. Do not use the legacy rollback/uninstall commands below
to replace a specific health or commissioning hold. Use the exact installed
runtime recorded by the latest accepted release receipt, not a guessed version.

The verified installation path and revision are recorded in
`standing-acceptance-2026-11-29.md`. The failed-query pilot at `runtime/pdac-standing-v1` is retained paused and unregistered.
The predecessor at `runtime/pdac` is retained
for rollback and its PCR-005 job stays at one attempt. These commands operate
only the new frozen runtime; code changes require a new versioned installation.

```sh
PDAC_CONTROL='/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime/pdac-standing-v2/control'
"$PDAC_CONTROL" status
```

Status shows last successful metadata discovery, the next scan due in UK time,
coverage and failures, requested model and live redacted budget state, source,
admission, metadata, scientific, fixture and natural-cycle counts, scientific
blockers, conditional review decisions, predecessor history and next action.
A due time is a policy target, not proof that a sleeping/logged-out Mac ran.
The service runs every 900 seconds while logged in and awake. Daily discovery
and advancement of known leads occur within that cycle, without a model call.

```sh
# Durable ordinary pause: active computation observes it at the next monitor poll.
"$PDAC_CONTROL" pause
"$PDAC_CONTROL" status

# Resume the already-authorized standing mandate; the model lane remains paused.
"$PDAC_CONTROL" resume

# Optional immediate bounded cycle, or forced metadata scan (never resets dedup).
"$PDAC_CONTROL" dispatch
"$PDAC_CONTROL" discover

# Defined submission interface. Paths must refer to a machine-readable assignment;
# real metadata bytes must already have matching successful provider receipts.
"$PDAC_CONTROL" submit --assignment /absolute/assignment.json

# Fresh read-only account/model/rate telemetry, never a reasoning turn.
"$PDAC_CONTROL" model-status

# Remove only the verified owned successor schedule, retain all evidence.
"$PDAC_CONTROL" uninstall

# Pause/unregister successor, verify no active successor consumer, then restore
# the known-good old worker after exact ownership/integrity/health checks.
"$PDAC_CONTROL" rollback
```

Rollback is not resumption of discovery: the old worker has its finite completed
benchmark and blocked queue. If rollback reports an active job or unverifiable
ownership, leave both evidence directories intact, inspect status and retry once
the reported active invocation has stopped. Do not delete locks, patch SQLite,
edit a snapshot, reset attempts or invoke Snakemake directly.

Each locked manifest includes type, protocol version, question ID, stream and
one typed source/input identity. An example of a permitted **metadata** assignment
is shown below; hashes/sizes must match actual staged evidence and cannot be
invented. The qualifier discovers no clinical effect.

```json
{
  "schema_version": 1,
  "assignment_type": "source_qualification",
  "protocol_version": "source-qualification-v1",
  "question_id": "source-qualification-v1:PCR-003:FIGSHARE:32699721.v1",
  "question": "Does this version identify the original Dilly cohort supplement?",
  "stream": "PCR-003",
  "inputs": [{
    "role": "primary",
    "source_id": "FIGSHARE:32699721.v1",
    "format": "figshare_article",
    "sha256": "REPLACE_WITH_ACTUAL_RETRIEVAL_SHA256",
    "size_bytes": 0
  }]
}
```

The published-control type `published_control_replication` uses the frozen
`pcr005-archived-v1` protocol and fixed archive identity. Migration custody rejects
its already-completed real input. The fixture route proves submission, locked
protocol, worker execution and independent numerical verification without
rerunning that real benchmark. No new scientific result is implied.

Runtime evidence is local: immutable `snapshot/`, `config.json`, predecessor
custody, acquisition blobs, retrieval/search ledger, assignment locks, worker
attempts, results, failures, cycle/health receipts, model status and weekly
digests. Raw source replies, patient data and individual measurements do not
belong in Git. Published operational receipts are aggregate and redacted.

Source retrieval problems retry at the next due scan; scientific blockers reopen
only on meaningful changed evidence. A corrupted verified output is blocked,
not recomputed to hide corruption. Interrupted attempts are bounded and retained.
No independent consumer exists for discovery outside this single owned service.
