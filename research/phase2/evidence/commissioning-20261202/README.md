# One-use commissioning evidence

See [the outcome report](../../commissioning-outcome-2026-12-02.md). These are
retained observations from the approved source revision `571c897`, followed by
offline audit work. `failed_paused` is the terminal outcome; successful metadata
verification does not imply accepted commissioning.

- `owner-*`, `execution-contract-*`: exact scope, disposition and preflight;
  initial context-digest version retained alongside its correction.
- `preparation-*`: plan, stdout, exact runtime file and independent custody review.
- `commission-output.json`: pre-stop terminal stdout. `commissioning-final.json`:
  exact marker after the guarded stop. `cycle-152.json`: discovery/job receipt.
- `selected-*`: metadata output, prospective admission and postflight. Raw
  metadata input remains at its hash-addressed local runtime path; no measurement
  dataset is included.
- `before-*`, `after-*`, `preservation-summary.json`, `terminal-independent-review.json`:
  actual host/custody evidence. `handoff-state-check.json` extends DB/marker and
  schedule identity to 10:40 UK without another SQLite or health probe.
- `new-lead-*`: bounded primary-method review, independent check and preserved
  original output-label error. Neither code nor measurement arrays were opened.
- `completion-*`: activation objective remains blocked; the owner merged the
  preceding PR during commissioning, requiring a separate evidence follow-up.

From the repository root, use the existing Python:

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B \
  research/phase2/evidence/commissioning-20261202/verify_receipts.py
```

This checks recorded bytes and cross-receipt identities only. It never reads the
installed runtime or dispatches a job. `verifier-controls.json` records an intact
positive control and detection of a corrupted output in an isolated temporary
copy. `verifier-development-note.json` retains the initial canonical/file-digest
mistake. The SHA manifest excludes itself and generated verification output;
Git history supplies their durable identity. Copied audit helper scripts retain
their original live-path assumptions and are evidence, not instructions to rerun
the commissioning procedure.
