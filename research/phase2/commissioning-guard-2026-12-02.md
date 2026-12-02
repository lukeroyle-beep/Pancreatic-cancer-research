# One-use diagnostic commissioning interface

This is isolated release preparation, not a release receipt. Neither preparation
nor commissioning has run against the installed worker. The [decision package](worker-release-decision-2026-12-02.md)
retains the unknown historical health subcheck and requires an explicit owner
disposition of that particular hold. The original cleanup and diagnostic tests
at checkpoint `c0b1176` remain historical evidence; this guard changes additional
executable files and needs the final revision's separate test/review receipt.

After a clean, reviewed source revision has been prepared using
[`prepare_v2_successor.py`](prepare_v2_successor.py), the fresh runtime contains
`preparation.json`. That file is an additional admission hold: ordinary resume,
dispatch and cycles cannot use the inherited `released=1` setting to bypass it.
An incomplete preparation retains the same effective hold and cannot be adopted
or retried automatically. The old v2 health pause and original predecessor's
operator pause are retained separately.

The new frozen control has one explicit interface:

```text
NEW_CONTROL commission --disposition /absolute/owner-disposition.json
```

`NEW_CONTROL` means the reviewed new runtime's generated control, not the
installed v2 control or a direct Snakemake invocation. This command must not be
run until Luke's explicit commissioning decision has been received. The
disposition is an operator record of that decision, not an independently
authenticated signature or approval generated from source text. Its exact JSON
fields are:

| Field | Required value |
|---|---|
| `schema_version` | `1` |
| `decision` | `approve_one_diagnostic_commissioning` |
| `authorized_by` | `Luke` |
| `attestation` | The actual explicit decision, including the unresolved historical subcheck and one-use scope |
| `preparation_sha256` | SHA-256 of the completed preparation receipt |
| `old_runtime`, `old_revision`, `old_config_sha256` | Exact values from that receipt |
| `old_pause_settings_sha256` | `key_for(old_pause_settings)`, using the repository's canonical JSON hash |
| `new_runtime`, `new_revision`, `new_config_sha256` | Exact values from that receipt |

The guard rejects missing, extra or mismatched identity fields before mutation.
It checks both copied ledgers against their preparation digests, retained
evidence, old and original holds, frozen source/environment and absent schedules.
Fixture mode cannot authorise production commissioning. A fixture that emulates
real-mode configuration tests control flow only; it is not live acceptance.

The lifecycle lock and existing successor cycle exclusion stay held from the
second identity check through temporary admission and restored pause. The old
v2 cycle and dispatcher exclusions stay held too; the existing worker path
retains original-predecessor and A398769 coordination. The guard creates a durable
`commissioning.json` claim before opening admission. A private in-process
context permits this one cycle; no assignment, command-line flag or environment
variable supplies that permission.

The command calls the existing cycle body with a forced public metadata scan.
Discovery may admit another eligible source before dispatch, so this promises
one eligible metadata qualification, not a particular previously queued hash.
Before the existing transactional worker claim, the receipt locks the selected
job key and immutable spec, including its protocol and source/input identity.
If another admission changes the first eligible job before the transaction,
the claim fails rather than selecting different evidence. Numerical jobs and
previously attempted jobs cannot use this commissioning path.

Acceptance requires a successful public search in this cycle, the current source
revision, exactly one additional completed/verified metadata attempt, the same
selected key/spec, a still-verified output and healthy postflight. Inherited
pilot flags, earlier results, a healthy spot check or an idle/deferred cycle do
not pass. No new scientific protocol or licensed-input decision is introduced.

Every terminal result leaves admission paused. A more specific health or
cleanup pause survives; the receipt retains the originating health settings.
On success the reason is `commissioning_verified_pending_activation`.
On ordinary failure or interruption the receipt consumes the disposition and
ordinary resume is blocked. If abrupt process death prevents a final ledger
write, the retained `claimed` marker is itself the effective durable hold, even
if the raw SQLite pause flag had temporarily become zero. Status, cycle,
dispatch and resume all enforce it; the receipt cannot be reused. Any surviving
attempt or process group still requires reviewed reconciliation, not a retry.

There is no schedule registration, activation or automatic rollback in this
command. After `accepted_paused`, ordinary resume is intentionally available to
the separately reviewed operator activation sequence; the guard does not grant
that authority or execute it. Existing current-revision pilot, custody, health,
ownership and natural-cycle checks still apply. A failed preparation or
commissioning must not invoke the legacy rollback that resumes the original
predecessor.

The exact failure cleanup command after that activation stage is:

```text
NEW_CONTROL commission-stop
```

It verifies the prepared runtime and commissioning identity, consumes further
commissioning authority, and establishes a durable admission hold before
touching a schedule. An existing specific health/operator/cleanup pause remains;
otherwise it records `commissioning_activation_failed`. It unregisters only a
verified owned successor schedule, retaining a plist when removal cannot be
verified. Unknown or foreign ownership does not permit a bootout. It never
resumes either ancestor. Safe quiescence additionally requires the cycle and
dispatcher exclusions and no unfinished attempt or running job. A busy
workflow must finish its pause/cleanup accounting before another stop check
can certify quiescence; cleanup retry is not commissioning retry. An unresolved
attempt requires separate reconciliation, with no reset of attempts or locks.

The focused tests in [`test_commissioning.py`](../../phase2/tests/test_commissioning.py)
cover successful and failed control flow, exact input selection, queue races,
preparation holds, fixture rejection, stale/incomplete pilots, explicit
interruptions and abrupt process exit. They use synthetic disposable ledgers,
fake schedule reads and no production worker, network, scientific job or model
turn. Final executable hashes and counts belong in the final test receipt.
