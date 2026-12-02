"""Bounded metadata-only inspection; never read outcomes or fitted results.

This source-review helper is not an installed worker executable or analysis type.
Use a pinned public archive outside Git. Output contains table schema, not values.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

MEMBERS = (
    "Singh_EDF8/Singh_EDF_8 c,d synergy plots.prism",
    "Singh_EDF8/Singh_EDF_8 a,c.prism",
    "Singh_EDF8/Singh_EDF_8 b,d.prism",
)
SHEET = re.compile(r"data/sheets/[A-Fa-f0-9-]{36}/sheet\.json\Z")
MAX_ARCHIVE = 5_000_000
MAX_PRISM = 2_000_000
MAX_JSON = 50_000


def read_bounded(archive, name, limit, audit):
    info = archive.getinfo(name)
    if info.file_size > limit:
        raise ValueError("metadata member exceeds bound")
    with archive.open(name) as source:
        data = source.read(limit + 1)
    if len(data) > limit:
        raise ValueError("metadata member exceeds bound")
    audit.append(name)
    return data


def inspect(path):
    path = Path(path)
    if path.stat().st_size > MAX_ARCHIVE:
        raise ValueError("archive exceeds bound")
    blob = path.read_bytes()
    report = {"archive_sha256": hashlib.sha256(blob).hexdigest(),
              "scope": "schema only; no outcome or analysis member opened",
              "members": []}
    with zipfile.ZipFile(io.BytesIO(blob)) as outer:
        if len(outer.namelist()) != len(set(outer.namelist())):
            raise ValueError("duplicate archive member")
        for name in MEMBERS:
            outer_audit = []
            data = read_bounded(outer, name, MAX_PRISM, outer_audit)
            row = {"name": name, "sha256": hashlib.sha256(data).hexdigest(),
                   "bytes": len(data), "opened_inner_members": [], "sheets": []}
            with zipfile.ZipFile(io.BytesIO(data)) as inner:
                names = inner.namelist()
                if len(names) > 3000 or len(names) != len(set(names)):
                    raise ValueError("invalid inner inventory")
                audit = row["opened_inner_members"]
                doc = json.loads(read_bounded(inner, "document.json", MAX_JSON, audit))
                row.update(format_version=doc.get("formatVersion"),
                           min_prism_version=doc.get("minPrismVersion"),
                           csv_members_present=sum(n.endswith("/data.csv") for n in names))
                for member in sorted(n for n in names if SHEET.fullmatch(n)):
                    sheet = json.loads(read_bounded(inner, member, MAX_JSON, audit))
                    table = sheet["table"]
                    row["sheets"].append({
                        "member": member, "title": sheet["title"],
                        "table_uid": table["uid"], "format": table.get("format"),
                        "data_format": table.get("dataFormat"),
                        "replicate_slots": table.get("replicatesCount"),
                        "dataset_reference_count": len(table.get("dataSets", [])),
                    })
            report["members"].append(row)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.archive), indent=2))
