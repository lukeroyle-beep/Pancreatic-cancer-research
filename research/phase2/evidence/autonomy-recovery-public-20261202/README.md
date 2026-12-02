# Reviewed public evidence for standing-autonomy recovery

`summary.json` contains aggregate research-operation results and exact identity
hashes. `startup-failure.json` records the decisive macOS denial with private
paths omitted. `source-review.json` records the primary-source eligibility
exclusion. These are derived records, not raw diagnostics or new biological data.

`local-evidence-digests.json` binds the original receipts retained on the Mac.
Those include the independently verified pilot, preparation custody, failed
natural startup and fresh host audit. The full records remain local because they
include host configuration, household telemetry and private paths. The earlier
engineering source/tests are in the sibling `autonomy-recovery-20261202` directory.

The natural timer fired but no new worker cycle or attempt ran. The release pilot
is verified; autonomous execution remains blocked by macOS Documents privacy.
Neither a passing test suite nor this receipt audit changes that conclusion.

Run the public consistency checks with:

```sh
python3 -B research/phase2/evidence/autonomy-recovery-public-20261202/verify_public.py
```

For the stronger local evidence check, add `--local-receipts PATH`, pointing to the
retained private receipt bundle. That check compares all original file hashes,
pilot input/output/admission identities, current counts and the natural failure.
It is read-only, uses no network, and never calls the worker or repeats a job.
The published validation distinguishes the public-only audit from this local
cross-check. Negative controls alter disposable copies only.

The publication manifest covers these reviewed public files. The generated
verification/control outputs and manifest itself are excluded to avoid recursive
hashes. Git history retains them. No scientific merge or publication is authorised
by this engineering draft.
