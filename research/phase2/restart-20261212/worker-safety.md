# Isolated PDAC restart safety: HOLD

This candidate is a safety-only change. It does not establish a safe PDAC restart
or a Mathematics-priority admission protocol. No live runtime, pause, queue,
schedule, peer lock, worker command, model call or scientific job was changed or
invoked. Mathematics retains priority through the 24 December 2026 checkpoint;
the checkpoint is not an automatic release date. The existing 900-second worker
timing and 08:00/20:00 reviews are outside this patch.

## Reproduced defects in unchanged source

The repository baseline is `c647e5c797afe8cfb5d1f6abeb3eb2342bc74853`.
The installed PDAC source is `409bb8454a6496fe51adece1c8cf50fd1a985fbd`;
the inspected Mathematics source is
`cad333f1a5d3b6b8857d2e50f3fb7161ff721328`.
The PDAC runner bytes and extracted function ASTs are identical in both readings.
The two separate hash-bound receipts are
[baseline-lock-order.json](baseline-lock-order.json) and
[installed-lock-order.json](installed-lock-order.json).

`reproduce_lock_order.py` reads source text only, extracts PDAC's exact
`exclusive`/`dispatch` functions and Mathematics' exact `dispatcher_lock`
function, and evaluates them against temporary synthetic roots. Snapshot checks
and the scientific claim body are stubbed; the queued fixture has no input data.
The installed modules are never imported or called against their runtimes.

Both reproductions establish:

- With the Mathematics directory absent, PDAC reaches the claim stub with just
  its own descriptor: the peer-lock check is skipped.
- With Mathematics holding its dispatcher lock first, PDAC returns
  `other_research_busy` and does not reach the claim.
- With PDAC entering first and retaining the Mathematics lock over a protected
  tick, the exact Mathematics lock function returns `None`. Its dispatcher maps
  that condition to `already_active`, so that invocation cannot claim work.

The tick is a deterministic ordering fixture, not a real scheduled event. These
are counterexamples to a priority guarantee, not evidence of how many live
Mathematics runs were previously missed.

## Candidate boundary

Real or unrecognised mode now returns
`restart_safety_mathematics_priority_unverified` before `dispatch` or `cycle`
acquires a cycle/dispatcher/peer lock, opens a ledger, performs discovery or
enters the review lane. The internal cycle entry has the same check. This return
does not overwrite any durable operator, health or other pause. Missing,
unreadable or malformed configuration also holds. There is no release flag,
calendar expiry or release override for these admission checks. The exact
configuration returned by snapshot verification is checked again before ledger
or discovery work, covering a fixture-to-real change between reads. Status
exposes the effective restart HOLD alongside `ledger_paused` and the unchanged
`durable_pause_reason`.

This patch does not guard every command-line entrypoint. Direct resume,
commissioning, rollback and manual review commands retain their separate
existing gates; no production invocation of those commands is authorised by
this source-only restart assessment.

The fixture peer-lock helper requires an existing canonical regular file and an
explicit device/inode/owner identity. It opens without creation or symlink
following and checks identity before and after flock. Missing or unreadable
files, links, unexpected owners/inodes/devices and observed replacement reject.
This helper is only an exclusion primitive. Real admission remains held even if
the lock is available and every fixture succeeds.

No changes were made to Mathematics code or its schedules, the worker's
300-second limit, resource limits, descriptor inheritance or process-group
cleanup. A synthetic leader-first fixture retained the peer lock in a
TERM-resistant descendant across a virtual protected tick. Existing cleanup
subsequently removed that group. A separate controlled timeout fixture confirms
that cleanup can fail to establish disappearance; a window plus a shared lock
therefore supplies no unconditional priority guarantee.

## Validation and limits

The initial safety tests and existing process cleanup tests passed **31 tests**.
They use temporary files, synthetic SQLite records and disposable sleeping
processes, with numerical-library thread limits set to one. No research source
payload, outcome array or external response was opened.

An initial broader regression command encountered Snakemake's default user-cache
write restriction. Two early fixture failures occurred before the interruption
fixture terminated pytest with exit 143. An isolated first-test rerun confirmed
`PermissionError` in Snakemake runtime-cache creation. A temporary Snakemake
profile then directed `runtime-source-cache-path` into disposable scratch; the
same first test passed. This changes test-cache placement only, not HOME,
installed software, production configuration or worker method. Subsequent test
results and hashes are recorded in `worker-tests.json`.

Independent review found a configuration reread race and incomplete status
visibility. The fixes add checks against the exact verified configuration and
preserve durable pause fields in effective status. The subsequent focused suite,
including synthetic configuration swaps, status, commissioning and the separate
review integration layer, passed **68 tests**. Historical test source bindings
are retained separately from the corrected source bindings.

The historical review/admission integration fixture uses a test-only monkeypatch
to exercise its separate stub-dispatch layer beneath the new hold. Real admission
HOLD tests independently forbid every lock, ledger, discovery and review call.
A historical commissioning fixture now expects the earlier safety HOLD rather
than reaching the old concurrent-cycle lock.

Commands used the existing Phase 1 Python, `-B`, and all six numerical-library
thread environment variables set to `1`:

```sh
python -B research/phase2/restart-20261212/reproduce_lock_order.py \
  --pdac-runner PDAC_SOURCE_COPY --math-runner MATHS_SOURCE_COPY --output RECEIPT
python -B -m pytest -q phase2/tests/test_restart_safety.py phase2/tests/test_process_cleanup.py
python -B -m pytest -q phase2/tests/test_runner.py phase2/tests/test_standing.py \
  phase2/tests/test_commissioning.py phase2/tests/test_review_activation.py
```

The last command uses the isolated Snakemake profile described above. These
fixtures establish the stated local safety behaviour only. They do not authorize
installation, prove production compatibility, prove hard real-time deadlines or
satisfy a natural scheduled acceptance test. Restart remains **HOLD**.
