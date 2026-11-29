# Commands and verification scope

Executed 29 November 2026 from the PDAC worktree. The runtime path was the
already installed real runtime, not a new queue. These are the operational
commands executed, in order; they are a historical receipt, not a script to
repeat against the now-enabled runtime.

```sh
git fetch origin main
git switch -c research/pdac-real-pilot-20261129 origin/main
git merge-base --is-ancestor 6a45a0516929bac3cd594d8681cbbb8546e216d9 HEAD

PDAC_CONTROL='/Users/lukesmacminim41/Documents/ChatGPT/Pancreatic Cancer Research/runtime/pdac/control'
"$PDAC_CONTROL" status
"$PDAC_CONTROL" resume --release-pause 'Luke, 2026-11-29: PR 4 now merged. Please initiate the real research workflow. Explicit release for the existing finite real queue and gated worker activation.'
"$PDAC_CONTROL" dispatch
"$PDAC_CONTROL" status
"$PDAC_CONTROL" install-launchd
"$PDAC_CONTROL" dispatch
"$PDAC_CONTROL" status
launchctl print "gui/$(id -u)/uk.lukeroyle.pdac.phase2"
```

The first dispatch returned `verified` in 5.202 seconds with `post_health=true`.
The second returned `idle`. No real attempt was retried. Before release, the
runtime was paused/unreleased and all five attempts were zero. An initial
sandboxed status call failed opening the external SQLite WAL; it was repeated
with approved filesystem access and did not perform research. No gate was
disabled to make the real run pass.

Read-only baseline and closeout probes used the frozen snapshot's
`runner.verify_snapshot`, `runner.status` and `health.probe` under the preserved
Phase 1 interpreter. Four household configuration SHA-256 values were compared
before/after, as were runtime configuration, output hash, output mtime and
attempt count. `before.json`, `after.json` and `noop.json` retain those values.
The launchd receipt preserves only relevant fields, excluding unrelated process
environment information.

The dispatcher launched the unchanged Snakemake workflow with `--cores 2
--scheduler greedy --nolock --rerun-incomplete`, one producer compute thread
and all six numerical-library thread variables set to 1. Acquisition used only
the locked URL in `input-provenance.json`. Runtime logs, original input and
SQLite remain outside Git. Snapshot/environment hashes and versions are in
`environment-and-source.json`.

No software implementation or protocol was changed, and the prior 39-test
fixture suite was not rerun for this operational/documentation-only change.
Current verification comprises the real runtime's primary/independent/historical
checks, the separately saved independent raw-table audit, actual health probes,
registration readback, no-op check and `git diff --check`. The independent audit
is run with the command in its JSON receipt. It reproduces point estimates and
integrity checks; it does not independently reproduce bootstrap intervals.

The WABI 2026 publisher PDF was inspected on this date: section 5, page 12:13
reports 73% and 45% across 1,960 sequences per method. Zenodo's page was not
readable through the web-view tool; the worker's bounded version-specific CSV
acquisition succeeded and matched the preregistered size and SHA-256.
