# PCR-004 successor input: outcome-masked Prism qualification

The [Driehuis follow-up](pcr004-feasibility-2026-12-02.md) moved input priority
to the actual Aronchik et al. Extended Data Figure 8 archive. This follow-up
advances that lead through document/table schema, still without reading outcome
arrays, fit outputs or graph images. It is manual source review permitted during
the worker pause; it is not an installed executable analysis or a queued worker
qualification result.

## What the archive contains

The outer source archive is pinned by SHA-256
`a0569f953c9c4c1ee32d5905c9fe007a947e281de9b72c442033491a27721301`.
Three `.prism` members are themselves ZIP documents. Their exact member hashes,
document versions, opened paths and selected schema are in the
[metadata receipt](evidence/milestone-20261202/pcr004-prism-schema.json).

| Member | Metadata observed | Scientific limitation |
|---|---|---|
| `Singh_EDF_8 c,d synergy plots.prism` | Four grouped `y_single` tables; titles distinguish HPAC Par/HPAC 0.03 and 6236/AZN or 6236/BBI. Four underlying `data.csv` members exist but were not opened. | The word synergy in a filename is not a defined synergy endpoint. The paper's matrix panels report percent of DMSO. A single-value layout does not preserve replicate identity by itself. |
| `Singh_EDF_8 a,c.prism` | Twelve sheet records, including original `xy`/`y_replicates` Azenosertib and parental/resistant combination tables, plus fitted curves/results views. Each original table declares `replicatesCount: 4`. | Four slots are a storage layout, not four independent experiments, nor evidence of two experiments times two wells. |
| `Singh_EDF_8 b,d.prism` | Twelve sheet records with analogous BBI-355 original tables and fitted views; original tables also declare four replicate slots. | Same unresolved provenance; fitted views cannot be counted as additional measurements. |

The primary [Extended Data Fig.8 caption](https://pmc.ncbi.nlm.nih.gov/articles/PMC13472880/)
states technical duplicates for the combination experiments, with one of two
independent experiments displayed. This is not reconciled by `replicatesCount`.
Empty slots, technical replicates, pooled experiments and another grouping remain
possible until labels and experiment provenance identify them. HPAC derivatives
remain one lineage for donor independence. No numerical target, concentration
units, matched controls or file-specific reuse decision is supplied by this
metadata inspection.

## Reproducible read boundary

The [reader](inspect_prism_metadata.py) reads only the three named outer members,
then `document.json` and UUID-named `data/sheets/*/sheet.json`. It emits selected
schema fields and titles; it excludes creator metadata. It never opens nested
`data.csv`, `data/sets`, analysis parameters/results, graph binaries or images.
Hashing the enclosing archive identifies its bytes without parsing outcomes.
The first exploratory inspection followed the same nested metadata boundary.

The [fixtures](test_prism_metadata.py) intercept every ZIP open and reject any
outcome read; sentinel outcomes are not emitted. Duplicate entries and size
limits are checked. Both tests passed on the unchanged Phase 1 Python, with no
random step. Run from the repository root:

```sh
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B -m pytest research/phase2/test_prism_metadata.py -q -p no:cacheprovider
/Users/lukesmacminim41/Research/environments/phase1/bin/python -B research/phase2/inspect_prism_metadata.py /private/tmp/pcr004-source-review-20261202/next-extended8.zip
```

These fixtures verify the read boundary, not a biological result. The helper is
not a complete scientific verifier and has not been added to the worker catalog.

## Next step and gate

Resolve experiment/replicate identifiers through source metadata and map the
published panel to its exact original table before any numerical reproduction.
The next decision package must specify question, experimental unit, endpoint,
normalization, controls, exclusions, handling of missing/technical wells,
rounding tolerance, rights and independent verification. A published percent-DMSO
panel reproduction would differ from a newly chosen synergy model; no Bliss,
Loewe or ZIP calculation is authorised by a filename. There is not yet a complete
numerical protocol for Luke to approve. Source-method qualification may continue
without a new permission request; outcome access and execution remain gated.
