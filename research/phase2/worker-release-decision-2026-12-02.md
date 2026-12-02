# One decision: guarded commissioning and conditional worker activation

**Decision scope:** approve one staged diagnostic commissioning of the carried-forward
`postflight_health` hold at the exact reviewed PR revision, followed by activation
only if that pilot and the existing installation gates pass. The historical
household subcheck is unknown. This explicitly disposes of that hold for one
bounded commissioning attempt; it does not establish its cause or permit a
blanket future resume. No production preparation, release or activation occurred
in this PR. Merging remains Luke's responsibility.

The owner decision follows Luke's instruction to **preserve health pauses** and
the missing historical diagnostic. The standing mandate permits its exact
reviewed successor and routine public-metadata work; it does not silently
dispose of this later durable hold. Isolated repair, review and fixture preparation
were already authorised and are complete. This is not a request to approve those
repairs again. No new biological method, licence decision, contact or publication
is requested.

## Tested change and retained uncertainty

The cleanup correction originated in checkpoint `c0b1176`: it checks the owned
process group after its leader exits, sends SIGTERM, waits at most five seconds,
escalates to SIGKILL and waits another bounded five seconds. Unfinished cleanup
records the attempt and a durable pause. Health failures retain an allowlisted
component and exception class. The historical postflight failure is localised
to service measurement; its exact Home Assistant/VM/collector subcheck was lost.
The independently reproduced cleanup defect is not asserted to have caused it.
A healthy present-day probe does not resolve that historical question.

The final source also includes two bounded operator helpers:

- [`prepare_v2_successor.py`](prepare_v2_successor.py) defaults to a read-only plan.
  Explicit preparation quiesces only the exactly owned v2 schedule, creates a
  fresh runtime atomically and preserves both ledgers, successful search cursors,
  due times, assignment locks, raw submissions, attempts, inputs, outputs and
  evidence. It retains `postflight_health`, release attestation and original
  predecessor `operator_pause`, including the one-attempt RNA archive. An early
  durable preparation marker blocks ordinary resume even after a partial clone
  inherits `released=1`. Existing targets, unknown consumers, changed source,
  active/unreconciled work or changed custody fail closed. It never dispatches,
  installs a schedule, resets discovery or resumes a predecessor.
- [`commissioning.py`](../../phase2/pdac/commissioning.py) binds an explicit owner
  disposition to the exact preparation, source/config and carried hold. It
  consumes that disposition before opening admission. Only its private process
  context can run the existing cycle during this interval. The actual selected
  unattempted metadata job/spec is recorded before the existing transactional
  claim. Exactly one verified metadata attempt, a current-revision successful
  public search, healthy postflight and the checked output are required. Every
  return, exception and interrupted-process marker leaves an effective hold.
  Success is `accepted_paused`; failure cannot be retried with the same runtime
  or ordinary resume. Neither helper changes numerical protocols or model gates.

[Worker tests](evidence/milestone-20261202/worker-test-summary.json) retain the
old cleanup failures and successful isolated checks. The preparation fixtures
include a synthetic 102-verified/one-queued ledger, original one-attempt RNA
custody, retained noninitial cursors, failures after cloning `released=1`, and
no-overwrite retry. Commissioning fixtures cover selected-job changes,
incomplete/current-revision evidence, unknown schedules, exceptions and abrupt
process exit. Final executable hashes and the complete suite are bound by the
[handoff review](evidence/milestone-20261202/handoff-review.json) and
[final test receipt](evidence/milestone-20261202/final-suite.json): **162 tests plus
18 subtests passed**. These are engineering fixtures, not new scientific results.

The old v1 migration's revision/cursor reset and legacy `rollback` are explicitly
excluded. Legacy `uninstall` also replaces the pause reason and must not be used
for this diagnostic release. Preserve the specific hold and retained receipts.

## Exact staged procedure after this one owner decision

The operator records Luke's approval, the **full reviewed PR commit SHA**, and the
unresolved historical subcheck in the release log before any host mutation.
The following variables denote those exact inputs; `REVIEWED_SHA` is the approved
40-character commit, not a moving branch name. `SOURCE` is a clean checkout of it.
A fresh current-state plan must still pass. The new runtime path must not exist;
preparation never adopts or overwrites it.

```sh
PDAC_BASE='/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime'
PDAC_OLD="$PDAC_BASE/pdac-standing-v2"
PDAC_NEW="$PDAC_BASE/pdac-standing-v3"
PDAC_PYTHON='/Users/lukesmacminim41/Research/environments/phase1/bin/python'
# SOURCE and REVIEWED_SHA are the clean checkout and exact owner-approved commit.
"$PDAC_PYTHON" -B "$SOURCE/research/phase2/prepare_v2_successor.py" \
  --old-root "$PDAC_OLD" --new-root "$PDAC_NEW" \
  --source-phase2 "$SOURCE/phase2" --expected-revision "$REVIEWED_SHA"
# Only after the approved plan and fresh environment/household/A398769 checks pass:
"$PDAC_PYTHON" -B "$SOURCE/research/phase2/prepare_v2_successor.py" \
  --old-root "$PDAC_OLD" --new-root "$PDAC_NEW" \
  --source-phase2 "$SOURCE/phase2" --expected-revision "$REVIEWED_SHA" --prepare
```

Independently compare `preparation.json` to retained v2/original custody and the
approved source; retain the plan and receipt locally. Populate one disposition
JSON with exactly the fields below from that receipt/config, plus Luke's actual
recorded approval text. No fabricated or fixture attestation is permitted. The
hashes bind the actual generated runtime to the already approved revision; they
do not create authority. SHA-256 of pause settings means `pdac.common.key_for`
on the complete recorded settings object.

```json
{
  "schema_version": 1,
  "decision": "approve_one_diagnostic_commissioning",
  "authorized_by": "Luke",
  "preparation_sha256": "ACTUAL_PREPARATION_FILE_SHA256",
  "old_runtime": "EXACT_OLD_RUNTIME",
  "old_revision": "a1bc9e75c700ae739d15b514d2781159582767c9",
  "old_config_sha256": "ACTUAL_OLD_CONFIG_SHA256",
  "old_pause_settings_sha256": "ACTUAL_CANONICAL_SETTINGS_SHA256",
  "new_runtime": "EXACT_NEW_RUNTIME",
  "new_revision": "FULL_OWNER_APPROVED_COMMIT_SHA",
  "new_config_sha256": "ACTUAL_NEW_CONFIG_SHA256",
  "attestation": "ACTUAL_RECORDED_OWNER_APPROVAL_REFERENCE_AND_TEXT"
}
```

Run the bounded pilot through the new frozen control:

```sh
"$PDAC_NEW/control" commission --disposition /absolute/owner-disposition.json
"$PDAC_NEW/control" status
```

It forces current-revision public discovery and permits **one eligible metadata
qualification through the existing queue**. Discovery can admit another eligible
metadata identity first; selection follows the existing priority/key order. The
previously queued identity and its zero attempts are preserved during preparation,
without promising it runs first. No manual scientific job or repeated RNA archive
is allowed. The unattended model lane stays paused, additional spend £0, and the
shared reserve is not consumed by an unattended model.

Only if the recorded pilot is `accepted_paused`, its exact selected output and
current-revision search are verified, all old/operator holds remain intact, and
fresh environment/household/A398769 checks pass, the **same staged owner decision**
permits these activation commands:

```sh
"$PDAC_NEW/control" resume
"$PDAC_NEW/control" install-launchd
"$PDAC_NEW/control" status
```

`standing.install` independently requires current-revision successful search and
verified qualification, postflight evidence, original predecessor custody and
pause, no predecessor registration, all verified output hashes and healthy host.
Generic resume is intentionally available after `accepted_paused` for this
conditional activation; the approval and operator check govern that boundary.
A successful pilot alone does not execute or authorise the activation commands
outside this scoped decision.

Observe the first natural cycle from the sole 900-second schedule while logged
in and awake, without manually adding or running a job. Verify its launchd trigger,
current revision, cycle/attempt/result and health receipts, and unchanged original
RNA custody. Registration, a fixture or exit code alone is not acceptance. A
sleeping Mac delays the observation; it does not justify a manual substitute.
Only accepted natural operation admits continuation of the existing bounded
metadata mandate. Any later durable health/operator pause remains in force.

A nonaccepted pilot, interrupted operation, failed activation, ownership ambiguity
or failed natural cycle ends this commissioning authority. Preserve every attempt,
marker and diagnostic; no automatic retry, new-runtime retry or legacy rollback.
Use the reviewed pause-preserving stop path described below to unregister only
an exactly owned successor and leave all consumers held. A partial preparation
already leaves v2 paused and the successor incomplete; retain both directories,
do not delete a target to retry. Source/theorem review remains permitted.

```sh
"$PDAC_NEW/control" commission-stop
"$PDAC_NEW/control" status
```

`commission-stop` validates this prepared runtime, writes a durable failed hold,
preserves an existing specific pause reason, and unregisters only its exactly
owned schedule. It requires verified schedule absence, workflow exclusions and
no unfinished attempt before reporting `quiescent=true`. Unknown ownership or
failed bootout retains the hold and plist; a busy/interrupted workflow retains
its accounting and reports non-quiescence. Observe its retained cleanup and
reconciliation before repeating **stop only** if necessary. Stopping never
reopens the consumed commissioning disposition or resumes either ancestor.
If exact source/receipt identity itself fails validation, do not substitute a
legacy resume/rollback command: preserve the error and investigate that identity.
No active process or completed result is inferred solely from a free leader PID.

Luke may approve this complete staged diagnostic release or retain the current
pause. No deadline or timer releases it. Live custody must be rechecked when the
decision arrives. Biological outcomes still require their separate complete
prospective packages; missing inputs and an undefined method are not presented
for advance numerical approval.
