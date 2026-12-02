# Bioinformatics source import

Imported on **2 December 2026** at the repository owner's request for the PCR-005
RNA inverse folding methods track.

## Scope and provenance

- Source: [lukeroyle-beep/Bioinformatics at
  `512777e4b72a412e80af1dc1f6ea40bb820e3522`](https://github.com/lukeroyle-beep/Bioinformatics/tree/512777e4b72a412e80af1dc1f6ea40bb820e3522),
  the observed `main` head. Source Git tree:
  `8d97a9848f399d8052d1144a0719d3eab2e3e6c9`.
- Destination: [bioinformatics/](bioinformatics/), preserving all relative paths,
  file bytes and Git modes. This dedicated directory prevents collisions with
  the destination's existing `src`, `tests`, `results` and `research` directories.
- Selection: **142 of 143 tracked files**, totalling **889,730 bytes**. The only
  excluded file is the upstream root `README.md`, interpreting the requested
  “.README” exclusion. No file literally named `.README` exists in the source.
  Hidden tracked files, including `.gitignore`, are included. Git history and
  `.git` metadata are not part of the imported snapshot.
- Destination base: `e4b4a004dda14442a58a0ab53ae99c06d50df649`.
- [Manifest](bioinformatics-manifest.json): complete selected inventory, file
  sizes, Git blob identifiers, Git modes and SHA-256 checksums; the excluded file
  is recorded separately. No source transformations were applied.

The snapshot includes Python algorithms, Lean proofs and pinned toolchain
configuration, model parameters, source specifications, research reports,
tests, packaging scripts, historical logs, positive controls and negative
results. Historical reports and embedded execution contracts retain their
original dates and context; they do not authorize new work. References inside
the unchanged files to the excluded README can be followed in the
[pinned upstream README](https://github.com/lukeroyle-beep/Bioinformatics/blob/512777e4b72a412e80af1dc1f6ea40bb820e3522/README.md).

The current request authorizes this repository import, superseding the absence
of import authorization recorded in the [27 November asset audit](../research/PCR-005/assets.md).
No upstream license file is present at the pinned commit. This import adds no
license grant for the snapshot and does not relabel it under the destination's
root license; original notices, attribution and third-party terms remain as
supplied. See also the [licensing context](../LICENSING.md).

## Verification and reproduction

Import environment: Darwin 25.6.0, arm64; Python 3.14.4; Git 2.54.0
(Apple Git-157). The import read each selected blob with `git cat-file blob`,
wrote its bytes without text decoding, and retained mode `100644`. All 142
selected entries are regular, non-executable files. There are no symlinks,
submodules or Git LFS pointers in the selected snapshot.

The acquisition and branch commands were:

```sh
git clone --depth 1 --branch main https://github.com/lukeroyle-beep/Bioinformatics.git /private/tmp/pdac-bioinformatics-source-20261202
git -C /private/tmp/pdac-bioinformatics-source-20261202 rev-parse HEAD
git clone --depth 1 --branch main https://github.com/lukeroyle-beep/Pancreatic-cancer-research.git /private/tmp/pdac-bioinformatics-import-20261202
git -C /private/tmp/pdac-bioinformatics-import-20261202 switch -c research/import-bioinformatics-20261202
```

For later reproduction, select the pinned commits explicitly if either remote
branch has moved. From the destination repository root, the following compares
the complete upstream tracked tree with the manifest and imported files. Pass
a local source checkout containing the pinned source commit:

```sh
python3 - /path/to/Bioinformatics <<'PY'
import hashlib, json, stat, subprocess, sys
from pathlib import Path

manifest = json.loads(Path('imports/bioinformatics-manifest.json').read_text())
root = Path(manifest['destination_prefix'])
def require(condition, message):
    if not condition:
        raise SystemExit(message)
def source_git(*args):
    return subprocess.check_output(['git', '-C', sys.argv[1], *args])

records = source_git('ls-tree', '-rz', '--full-tree', manifest['source_commit'])
actual = []
for record in records.split(b'\0'):
    if not record:
        continue
    metadata, name = record.split(b'\t', 1)
    mode, kind, blob = metadata.decode().split()
    require(kind == 'blob' and mode == '100644', 'Unexpected source entry')
    data = source_git('cat-file', 'blob', blob)
    actual.append(dict(path=name.decode(), git_mode=mode, git_blob_sha1=blob,
                       size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
selected = [entry for entry in actual if entry['path'] != 'README.md']
excluded = [entry for entry in actual if entry['path'] == 'README.md']
require(selected == manifest['files'], 'Source inventory or manifest mismatch')
require(excluded == manifest['excluded_files'], 'README exclusion mismatch')
require(len(actual) == 143 and len(selected) == 142, 'Unexpected file count')
paths = {str(path.relative_to(root)) for path in root.rglob('*')
         if path.is_file() or path.is_symlink()}
require(paths == {entry['path'] for entry in selected}, 'Import inventory mismatch')
for entry in selected:
    path = root / entry['path']
    require(stat.S_ISREG(path.lstat().st_mode), f'Not a regular file: {path}')
    require(not path.stat().st_mode & 0o111, f'Unexpected executable mode: {path}')
    data = path.read_bytes()
    require(len(data) == entry['size_bytes'], f'Size mismatch: {path}')
    require(hashlib.sha256(data).hexdigest() == entry['sha256'], f'Hash mismatch: {path}')
print('PASS: 142 exact imported files; only README.md excluded')
PY
```

The import checks passed for all 142 selected files. All 14 Python source files
passed syntax parsing without execution, and all 24 entries in the archived
11 October Stage 4 proof receipt retained their recorded SHA-256 values. Of the
222 pre-existing destination files, only the two PCR-005 documentation files
were edited to identify this import; the other 220 retained their bytes.

These checks cover complete inventory, byte identity, file modes, exclusion
and preservation of existing destination files. No new scientific hypothesis, dataset,
endpoint, exclusion, random seed or experimental outcome is introduced by this
transfer. Archived results are historical source material, not results produced
by the import. Imported research runners and Lean builds were not executed;
some runners overwrite tracked result files. The existing
[asset audit and proof reproduction](../research/PCR-005/assets.md) retain their
own scope and dates. New scientific analysis or publication requires the
repository's protocol and human scientific review.
