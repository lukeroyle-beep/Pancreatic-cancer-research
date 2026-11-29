"""Review the identity and declarations of public source metadata."""
import json
import re
import sqlite3
from urllib.parse import urlsplit

from .common import key_for

GSE = re.compile(r"GSE[1-9][0-9]{0,9}")
EUROPE_PMC = re.compile(r"(?:MED:[1-9][0-9]{0,8}|PMC:PMC[1-9][0-9]{0,8})")
FIGSHARE = re.compile(r"FIGSHARE:([1-9][0-9]{0,11})\.v([1-9][0-9]{0,4})")
PMID = re.compile(r"[1-9][0-9]{0,8}")
PMCID = re.compile(r"PMC[1-9][0-9]{0,8}")
DOI = re.compile(r"10\.[0-9]{4,9}/[-._;()/:a-z0-9]+")
GEO_FIELDS = (
    "^SERIES", "!Series_geo_accession", "!Series_status", "!Series_last_update_date",
    "!Series_platform_id", "!Series_sample_id",
    "!Series_pubmed_id", "!Series_supplementary_file", "!Series_overall_design",
)
EPMC_FIELDS = (
    "source", "id", "pmid", "pmcid", "doi", "isOpenAccess", "license", "inPMC",
    "hasSuppl", "hasData", "hasPDF",
)
GEO_LINE = re.compile(r"(?P<key>\^SERIES|!Series_[A-Za-z0-9_/]+) = (?P<value>.*)")


class IndependentMetadataMismatch(ValueError):
    """The verifier did not agree with the primary interpretation."""


def source_identity(format_name, source_id):
    pattern = {"geo_soft": GSE, "europepmc_core": EUROPE_PMC, "figshare_article": FIGSHARE}.get(format_name)
    if pattern is None or type(source_id) is not str or not pattern.fullmatch(source_id):
        raise ValueError("invalid source identity")
    return source_id


def unique_object(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError("duplicate JSON key")
        fields[name] = value
    return fields


def invalid_number(_):
    raise ValueError("invalid metadata number")


def epmc_primary(payload):
    root = json.loads(payload, object_pairs_hook=unique_object, parse_constant=invalid_number)
    if type(root) is not dict or type(root.get("hitCount")) is not int or root["hitCount"] != 1:
        raise ValueError("exactly one Europe PMC record required")
    wrapper = root.get("resultList")
    results = wrapper.get("result") if type(wrapper) is dict else None
    if type(results) is not list or len(results) != 1 or type(results[0]) is not dict:
        raise ValueError("invalid Europe PMC result wrapper")
    return {key: results[0].get(key) for key in EPMC_FIELDS}


def epmc_independent(payload):
    try:
        with sqlite3.connect(":memory:") as connection:
            root_kinds = connection.execute(
                "SELECT json_type(?1), json_type(?1,'$.hitCount'), json_extract(?1,'$.hitCount'),"
                "json_type(?1,'$.resultList.result'), json_array_length(?1,'$.resultList.result'),"
                "json_type(?1,'$.resultList.result[0]')", (payload,),
            ).fetchone()
            if root_kinds != ("object", "integer", 1, "array", 1, "object"):
                raise ValueError("invalid independent Europe PMC result wrapper")
            fields = connection.execute(
                "SELECT key, value, type FROM json_each(?, '$.resultList.result[0]')",
                (payload,),
            ).fetchall()
    except sqlite3.DatabaseError as error:
        raise ValueError("SQLite metadata reader failed") from error
    selected = {name: None for name in EPMC_FIELDS}
    seen = set()
    for key, value, kind in fields:
        if key in seen:
            raise ValueError("duplicate independent record key")
        seen.add(key)
        if key in selected:
            if kind not in ("text", "null"):
                raise ValueError("unexpected selected Europe PMC field type")
            selected[key] = value
    return selected



FIGSHARE_FIELDS = ("id", "version", "doi", "resource_doi", "is_public", "is_confidential")
FIGSHARE_LICENSE = ("name", "url")
FIGSHARE_FILE = ("id", "name", "size", "is_link_only", "download_url", "supplied_md5", "computed_md5")


def figshare_primary(payload):
    record = json.loads(payload, object_pairs_hook=unique_object, parse_constant=invalid_number)
    if type(record) is not dict or type(record.get("files")) is not list:
        raise ValueError("invalid Figshare record")
    license_record = record.get("license")
    files = record["files"]
    if type(license_record) is not dict or any(type(entry) is not dict for entry in files):
        raise ValueError("invalid Figshare rights or file records")
    return (
        {field: record.get(field) for field in FIGSHARE_FIELDS},
        {field: license_record.get(field) for field in FIGSHARE_LICENSE},
        [{field: entry.get(field) for field in FIGSHARE_FILE} for entry in files],
    )


def figshare_independent(payload):
    def select(connection, document, fields):
        result = {}
        for key, value, kind in connection.execute("SELECT key,value,type FROM json_each(?)", (document,)):
            if key not in fields:
                continue
            if key in result or kind not in ("text", "integer", "true", "false", "null"):
                raise ValueError("invalid selected Figshare field")
            result[key] = bool(value) if kind in ("true", "false") else value
        return {field: result.get(field) for field in fields}

    try:
        with sqlite3.connect(":memory:") as connection:
            kinds = connection.execute(
                "SELECT json_type(?1), json_type(?1, '$.license'), json_type(?1, '$.files')",
                (payload,),
            ).fetchone()
            if kinds != ("object", "object", "array"):
                raise ValueError("independent Figshare wrapper mismatch")
            record = select(connection, payload, FIGSHARE_FIELDS)
            license_object = connection.execute("SELECT json_extract(?, '$.license')", (payload,)).fetchone()[0]
            files = []
            for document, kind in connection.execute("SELECT value,type FROM json_each(?, '$.files')", (payload,)):
                if kind != "object":
                    raise ValueError("independent Figshare file wrapper mismatch")
                files.append(select(connection, document, FIGSHARE_FILE))
            return record, select(connection, license_object, FIGSHARE_LICENSE), files
    except sqlite3.DatabaseError as error:
        raise ValueError("SQLite Figshare metadata reader failed") from error


def normalized_doi(value):
    return selected_value(value.lower() if type(value) is str else value, DOI)


def figshare_metadata(fields, expected):
    record, license_record, files = fields
    article, version = map(int, FIGSHARE.fullmatch(expected).groups())
    if (type(record["id"]) is not int or type(record["version"]) is not int
            or (record["id"], record["version"]) != (article, version)):
        raise ValueError("Figshare versioned identity mismatch")
    if record["is_public"] is not True or record["is_confidential"] is not False or len(files) > 100:
        raise ValueError("public non-confidential bounded Figshare record required")
    doi, article_doi = normalized_doi(record["doi"]), normalized_doi(record["resource_doi"])
    license_name = article_license(license_record["name"])
    license_url = article_license(license_record["url"])
    if license_name != "unresolved" and re.sub(r"-[1-4]\.0$", "", license_url) == license_name:
        declared_license = license_url
    else:
        declared_license = "unresolved"
    inventory = []
    ids = set()
    for entry in files:
        file_id, size = entry["id"], entry["size"]
        name = selected_value(entry["name"], re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,159}"))
        if (type(file_id) is not int or not 1 <= file_id <= 999999999999
                or file_id in ids or name is None or type(size) is not int or size < 1
                or entry["is_link_only"] is not False
                or entry["download_url"] != f"https://ndownloader.figshare.com/files/{file_id}"):
            raise ValueError("invalid deposited file inventory")
        ids.add(file_id)
        pattern = re.compile(r"[a-f0-9]{32}")
        computed = selected_value(entry["computed_md5"] or None, pattern)
        supplied = selected_value(entry["supplied_md5"] or None, pattern)
        digest_status = "unresolved"
        if computed is not None and supplied is not None:
            digest_status = "provider_fields_agree" if computed == supplied else "provider_fields_disagree"
        inventory.append({"provider_file_id": file_id, "filename": name, "declared_bytes": size,
                          "provider_computed_md5": computed, "submitter_md5": supplied, "md5_declarations": digest_status})
    return {
        "origin": "Figshare versioned deposit",
        "source_id": expected,
        "version": version,
        "identifiers": {"deposit_id": article, "deposit_doi": doi, "related_article_doi": article_doi},
        "deposit_license": declared_license,
        "inventory": {"files_listed": sorted(inventory, key=lambda file: file["provider_file_id"]),
                      "methods_inventory": "not_provided_by_deposit_metadata"},
    }


def geo_primary(payload):
    fields = {key: [] for key in GEO_FIELDS}
    for line in payload.splitlines():
        if not line.strip():
            continue
        match = GEO_LINE.fullmatch(line)
        if match is None:
            raise ValueError("only GEO Series SOFT brief metadata is admissible")
        if match["key"] in fields:
            fields[match["key"]].append(match["value"])
    return fields


def geo_independent(payload):
    fields = {key: [] for key in GEO_FIELDS}
    for line in payload.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            continue
        key, divider, value = line.partition(" = ")
        if not divider or (key != "^SERIES" and not key.startswith("!Series_")):
            raise ValueError("unexpected record in independent GEO reader")
        if key in fields:
            fields[key].append(value)
    return fields


def selected_value(value, pattern):
    if value is None:
        return None
    if type(value) is not str or not pattern.fullmatch(value):
        raise ValueError("invalid public metadata identity or version")
    return value


def declaration(value):
    if value is None:
        return "unknown"
    if value not in ("Y", "N"):
        raise ValueError("invalid Europe PMC declaration")
    return {"Y": "yes", "N": "no"}[value]


def article_license(value):
    if value is None:
        return "unresolved"
    if type(value) is not str:
        raise ValueError("invalid article license declaration")
    normalized = value.lower().strip().removeprefix("https://").removeprefix("http://")
    normalized = normalized.removeprefix("creativecommons.org/licenses/").replace("/", "-").rstrip("-")
    if re.fullmatch(r"cc[ -]by(?:[- ](?:nc|sa|nd)){0,2}(?:[- ][1-4]\.0)?", normalized):
        return normalized.replace(" ", "-")
    if re.fullmatch(r"by(?:-(?:nc|sa|nd)){0,2}-[1-4]\.0", normalized):
        return "cc-" + normalized
    return "unresolved"


def article_metadata(fields, expected):
    source = fields["source"]
    pmid = selected_value(fields["pmid"], PMID)
    pmcid = selected_value(fields["pmcid"], PMCID)
    if source == "MED":
        matched = fields["id"] == pmid and f"MED:{pmid}" == expected
    elif source == "PMC":
        matched = fields["id"] == pmcid and f"PMC:{pmcid}" == expected
    else:
        matched = False
    if not matched:
        raise ValueError("Europe PMC article identity mismatch")
    raw_doi = fields["doi"]
    doi = selected_value(raw_doi.lower() if type(raw_doi) is str else raw_doi, DOI)
    open_access = declaration(fields["isOpenAccess"])
    license_name = article_license(fields["license"])
    if open_access == "no" and license_name != "unresolved":
        article_rights = "declarations_conflict"
    elif license_name != "unresolved":
        article_rights = "license_declared_in_index"
    else:
        article_rights = "unresolved"
    return {
        "origin": "Europe PMC index",
        "source_id": expected,
        "identifiers": {"pmid": pmid, "pmcid": pmcid, "doi": doi},
        "declared_open_access": open_access,
        "declared_article_license": license_name,
        "article_rights": article_rights,
        "inventory": {
            "in_pmc": declaration(fields["inPMC"]),
            "has_supplement_index_flag": declaration(fields["hasSuppl"]),
            "has_data_index_flag": declaration(fields["hasData"]),
            "has_pdf_index_flag": declaration(fields["hasPDF"]),
            "methods_inventory": "not_provided_by_bibliographic_index",
        },
    }


def geo_metadata(fields, expected):
    if fields["^SERIES"] != [expected] or fields["!Series_geo_accession"] != [expected]:
        raise ValueError("GEO Series identity mismatch")
    update = fields["!Series_last_update_date"]
    if len(update) > 1:
        raise ValueError("ambiguous GEO source version")
    version = selected_value(update[0], re.compile(r"[A-Za-z]{3} [0-9]{1,2} [0-9]{4}")) if update else None
    status = fields["!Series_status"]
    if len(status) != 1 or not re.fullmatch(r"Public on [A-Za-z]{3} [0-9]{1,2} [0-9]{4}", status[0]):
        raise ValueError("public GEO series status required")
    formats = set()
    for locator in fields["!Series_supplementary_file"]:
        if locator == "NONE":
            continue
        link = urlsplit(locator)
        accession_dir = f"/{expected}/suppl/"
        name = link.path.split("/")[-1]
        if (link.scheme not in ("ftp", "https") or link.netloc != "ftp.ncbi.nlm.nih.gov"
                or accession_dir not in link.path or link.query or link.fragment
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,159}", name)):
            raise ValueError("unexpected GEO supplemental locator")
        formats.add(name)
    platforms = sorted(set(fields["!Series_platform_id"]))
    if any(not re.fullmatch(r"GPL[1-9][0-9]{0,8}", platform) for platform in platforms):
        raise ValueError("invalid GEO platform identifier")
    pubmed = sorted(set(fields["!Series_pubmed_id"]))
    for pmid in pubmed:
        selected_value(pmid, PMID)
    samples = fields["!Series_sample_id"]
    if any(not re.fullmatch(r"GSM[1-9][0-9]{0,9}", sample) for sample in samples):
        raise ValueError("invalid GEO sample inventory")
    return {
        "origin": "NCBI GEO Series",
        "source_id": expected,
        "identifiers": {"accession": expected, "pubmed_ids": pubmed},
        "declared_series_last_update": version,
        "declared_series_access": "public",
        "inventory": {
            "platform_accessions": platforms,
            "distinct_sample_accessions_listed": len(set(samples)),
            "sample_accession_inventory_sha256": key_for(sorted(set(samples))),
            "supplement_filenames_listed": sorted(formats),
            "overall_design_declaration": "present" if fields["!Series_overall_design"] else "unresolved",
        },
    }


def metadata(payload, format_name, source_id, *, independent=False):
    """Read only a fixed set of fields. Never export narrative or linked payloads."""
    source_identity(format_name, source_id)
    content = payload.decode("utf-8")
    if format_name == "geo_soft":
        reader = geo_independent if independent else geo_primary
        return geo_metadata(reader(content), source_id)
    if format_name == "figshare_article":
        reader = figshare_independent if independent else figshare_primary
        return figshare_metadata(reader(content), source_id)
    reader = epmc_independent if independent else epmc_primary
    return article_metadata(reader(content), source_id)


def substantive_metadata(fields):
    """Keep the GEO update date in provenance and out of scientific identity."""
    return {name: value for name, value in fields.items() if name != "declared_series_last_update"}


def semantic_metadata(payload, format_name, source_id):
    bounds = {"geo_soft": 50000, "europepmc_core": 250000, "figshare_article": 250000}
    if type(payload) is not bytes or format_name not in bounds or not 1 <= len(payload) <= bounds[format_name]:
        raise ValueError("invalid or oversized metadata payload")
    return substantive_metadata(metadata(payload, format_name, source_id))


def execute_qualification(root, manifest):
    from .admission import read_input

    entry, = manifest["inputs"]
    payload = read_input(root, entry)
    args = (payload, entry["format"], entry["source_id"])
    primary = metadata(*args)
    try:
        verification = metadata(*args, independent=True)
    except ValueError as error:
        raise IndependentMetadataMismatch("independent metadata reader rejected input") from error
    if primary != verification or key_for(substantive_metadata(primary)) != entry["metadata_sha256"]:
        raise IndependentMetadataMismatch("independent metadata interpretation disagreement")
    return {
        "kind": manifest["mode"],
        "assignment_type": manifest["assignment_type"],
        "classification": "public_source_metadata_qualification",
        "verified": True,
        "source_metadata": primary,
        "source_payload_sha256": entry["sha256"],
        "verification": {
            "independent_reader": "line partition" if entry["format"] == "geo_soft" else "SQLite JSON",
            "basis": "same pinned metadata response",
            "source_origin_technical_check": "provider retrieval receipt bound to locked bytes" if entry.get("provider_retrieval") else "fixture only; no public acquisition attested",
            "external_outcome_access": "none",
        },
        "evidence_decision": {
            "linked_file_access": "unresolved",
            "linked_file_rights": "unresolved",
            "scientific_suitability": "unresolved",
            "stream_gate": manifest["priority_inputs"]["remaining_scientific_gate"],
            "human_scientific_review_required": True,
        },
    }
