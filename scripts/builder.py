#!/usr/bin/env python
# This script intended to enrich data of catalogs entries

import copy
import logging
import typer
import datetime
import re
from urllib.parse import urlparse
import requests
from requests.exceptions import ConnectionError

import yaml

from dpr.yaml_io import Loader, Dumper
import csv
import glob
import json
import os
import shutil
import pprint
import tqdm
import zstandard as zstd
import duckdb
import hashlib
import subprocess
from dataclasses import dataclass, field
from collections import defaultdict, Counter
from typing import List, Dict, Any, Optional

from national_catalog import check_is_national_flag
from dpr.urls import canonicalize_url, host_from_url, normalize_host_for_id
from constants import (
    ENTRY_TEMPLATE,
    CUSTOM_SOFTWARE_KEYS,
    MAP_SOFTWARE_ALLOWED_CATALOG_TYPES,
    MAP_SOFTWARE_OWNER_CATALOG_TYPE,
    MAP_CATALOG_TYPE_SUBDIR,
    DOMAIN_LOCATIONS,
    DEFAULT_LOCATION,
    COUNTRIES_LANGS,
    COUNTRIES,
    SOFTWARE_NAME_ALIASES,
    SOFTWARE_IDS_PATH,
    render_software_ids_yaml,
    ACCESS_MODE_ALLOWED,
    ACCESS_MODE_PREFERRED,
    COVERAGE_LEVELS_ALLOWED,
    CENTRAL_OWNER_TYPES,
    GOVERNMENT_OWNER_TYPES,
    CANONICAL_TOPIC_TYPES,
    IS_NATIONAL_MAX_PER_GROUP,
    BOILERPLATE_DESCRIPTION_MIN_LENGTH,
    BOILERPLATE_DESCRIPTION_MIN_COPIES,
    BOILERPLATE_DESCRIPTION_PHRASES,
    ENDPOINT_TYPE_ALIASES,
    CATALOG_TYPE_ALLOWED,
    STATUS_ALLOWED,
    API_STATUS_ALLOWED,
    ENRICHMENT_ISSUE_PREFIXES,
    ENRICHMENT_ISSUE_TYPES,
    PATH_COUNTRY_ALLOWLIST,
    PATH_COUNTRY_ALIASES,
)
from dpr.jsonl import load_jsonl
from dpr.reports import read_jsonl_issues
from dpr.yaml_io import iter_yaml_files as _iter_yaml_files

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Get script directory and repository root for path resolution
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)

ROOT_DIR = os.path.join(_REPO_ROOT, "data", "entities")
SCHEDULED_DIR = os.path.join(_REPO_ROOT, "data", "scheduled")
SOFTWARE_DIR = os.path.join(_REPO_ROOT, "data", "software")
DATASETS_DIR = os.path.join(_REPO_ROOT, "data", "datasets")
UNPROCESSED_DIR = os.path.join(_REPO_ROOT, "data", "_unprocessed")
SUBREGIONS_DIR = os.path.join(_REPO_ROOT, "data", "reference", "subregions")
SUBREGIONS_CSV = os.path.join(SUBREGIONS_DIR, "ISO3166-2.CSV")
SUBREGIONS_CSV_LEGACY = os.path.join(SUBREGIONS_DIR, "IP2LOCATION-ISO3166-2.CSV")


def get_subregions_csv_path():
    """Return preferred subregions reference path with legacy fallback."""
    if os.path.exists(SUBREGIONS_CSV):
        return SUBREGIONS_CSV
    if os.path.exists(SUBREGIONS_CSV_LEGACY):
        logger.warning(
            "Using legacy subregions reference %s. Regenerate %s via "
            "scripts/refresh_subregion_reference.py",
            SUBREGIONS_CSV_LEGACY,
            SUBREGIONS_CSV,
        )
        return SUBREGIONS_CSV_LEGACY
    return SUBREGIONS_CSV


_LANGS_REF_CACHE = None
_COUNTRY_LANGS_CACHE = None
_OWNER_TYPES_CACHE = None
_SUBREGION_NAMES_CACHE = None
_WRITE_VALIDATOR_CACHE = None


def load_langs_reference() -> Dict[str, str]:
    """Return {lang_code: lang_name} from data/reference/langs.csv (TSV)."""
    global _LANGS_REF_CACHE
    if _LANGS_REF_CACHE is None:
        path = os.path.join(_REPO_ROOT, "data", "reference", "langs.csv")
        langs = {}
        with open(path, "r", encoding="utf8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                code = (row.get("code") or "").strip().upper()
                name = (row.get("name") or "").strip()
                if code and name:
                    langs[code] = name
        _LANGS_REF_CACHE = langs
    return _LANGS_REF_CACHE


def load_country_langs() -> Dict[str, str]:
    """Return {country_alpha2: lang_code} from data/reference/country_langs.csv (TSV)."""
    global _COUNTRY_LANGS_CACHE
    if _COUNTRY_LANGS_CACHE is None:
        path = os.path.join(_REPO_ROOT, "data", "reference", "country_langs.csv")
        mapping = {}
        with open(path, "r", encoding="utf8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                alpha2 = (row.get("alpha2") or "").strip().upper()
                langcode = (row.get("langcode") or "").strip().upper()
                if alpha2 and langcode:
                    mapping[alpha2] = langcode
        _COUNTRY_LANGS_CACHE = mapping
    return _COUNTRY_LANGS_CACHE


def resolve_lang_entry(lang: str) -> Dict[str, str]:
    """Resolve a language code to a schema-valid {id, name} dict.

    Accepts case-insensitive codes and locale forms (``zh-TW`` falls back to
    ``ZH``). Raises ValueError for codes absent from langs.csv.
    """
    langs_ref = load_langs_reference()
    code = lang.strip().upper()
    if code not in langs_ref and "-" in code:
        code = code.split("-", 1)[0]
    if code not in langs_ref:
        raise ValueError(f"Unknown language code '{lang}' (not in data/reference/langs.csv)")
    return {"id": code, "name": langs_ref[code]}


def default_lang_for_country(country_id: Optional[str]) -> Optional[Dict[str, str]]:
    """Return the {id, name} language entry for a country code, or None."""
    if not country_id:
        return None
    code = load_country_langs().get(str(country_id).upper())
    if not code:
        return None
    langs_ref = load_langs_reference()
    if code not in langs_ref:
        return None
    return {"id": code, "name": langs_ref[code]}


def load_owner_type_vocabulary() -> tuple:
    """Return (canonical set, synonym->canonical dict) from owner_types.yaml."""
    global _OWNER_TYPES_CACHE
    if _OWNER_TYPES_CACHE is None:
        path = os.path.join(_REPO_ROOT, "data", "reference", "owner_types.yaml")
        with open(path, "r", encoding="utf8") as f:
            data = yaml.load(f, Loader=Loader) or {}
        canonical = set(data.get("canonical") or [])
        synonyms = dict(data.get("synonyms") or {})
        _OWNER_TYPES_CACHE = (canonical, synonyms)
    return _OWNER_TYPES_CACHE


def canonical_owner_type(owner_type: str) -> str:
    """Return the canonical owner type, raising ValueError for unknown values."""
    canonical, synonyms = load_owner_type_vocabulary()
    if owner_type in canonical:
        return owner_type
    if owner_type in synonyms:
        return synonyms[owner_type]
    raise ValueError(
        "Unknown owner type '%s'. Canonical values: %s"
        % (owner_type, ", ".join(sorted(canonical)))
    )


def load_subregion_names() -> Dict[str, str]:
    """Return {subregion_code: subdivision_name} from the ISO 3166-2 reference."""
    global _SUBREGION_NAMES_CACHE
    if _SUBREGION_NAMES_CACHE is None:
        names = {}
        with open(get_subregions_csv_path(), "r", encoding="utf8", newline="") as f:
            for row in csv.reader(f):
                if not row or row[0] == "code":
                    continue
                names[row[0].strip().upper()] = row[1].strip() if len(row) > 1 else ""
        _SUBREGION_NAMES_CACHE = names
    return _SUBREGION_NAMES_CACHE


def validate_subregion(subregion: str, country_id: Optional[str]) -> Dict[str, str]:
    """Validate an ISO 3166-2 code; return {id, name}. Raises ValueError."""
    names = load_subregion_names()
    code = subregion.strip().upper()
    if code not in names:
        raise ValueError(
            "Unknown subregion '%s' (not in %s)" % (subregion, get_subregions_csv_path())
        )
    if country_id and not code.startswith(str(country_id).upper() + "-"):
        raise ValueError(
            "Subregion '%s' does not belong to country '%s'" % (code, country_id)
        )
    return {"id": code, "name": names[code]}


def get_write_validator():
    """Cerberus validator for freshly written records (uid relaxed).

    New records receive their uid from the `assign` step after writing, so the
    write-time check enforces every schema rule except uid presence.
    """
    global _WRITE_VALIDATOR_CACHE
    if _WRITE_VALIDATOR_CACHE is None:
        from cerberus import Validator

        schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "catalog.json")
        with open(schema_file, "r", encoding="utf8") as f:
            schema = json.load(f)
        if "uid" in schema:
            schema["uid"] = {**schema["uid"], "required": False}
        _WRITE_VALIDATOR_CACHE = Validator(schema)
    return _WRITE_VALIDATOR_CACHE


def validate_record_for_write(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return Cerberus errors dict for a record about to be written ({} if valid)."""
    v = get_write_validator()
    if v.validate(record):
        return {}
    return dict(v.errors)


app = typer.Typer()


def load_jsonl_zst(filepath):
    """Load and decompress JSONL.zst file"""
    data = []
    dctx = zstd.ZstdDecompressor()
    with open(filepath, "rb") as f:
        with dctx.stream_reader(f) as reader:
            text_stream = reader.read().decode("utf-8")
            for line in text_stream.strip().split("\n"):
                if line:
                    data.append(json.loads(line))
    return data


def load_dataset_jsonl(filename: str):
    """Load a datasets JSONL file, falling back to the .zst copy if needed.

    Uncompressed catalogs.jsonl is not kept in data/datasets (GitHub size
    limits); use this helper or catalogs.jsonl.zst.
    """
    jsonl_path = os.path.join(DATASETS_DIR, filename)
    if filename.endswith(".zst"):
        return load_jsonl_zst(jsonl_path)
    zst_path = jsonl_path + ".zst"
    if os.path.exists(jsonl_path):
        return load_jsonl(jsonl_path)
    if os.path.exists(zst_path):
        logger.info(
            "Loading compressed dataset %s", os.path.basename(zst_path)
        )
        return load_jsonl_zst(zst_path)
    raise FileNotFoundError(
        f"Dataset not found: {jsonl_path} (or {os.path.basename(zst_path)})"
    )


def remove_uncompressed_jsonl(jsonl_filename: str) -> None:
    """Delete an uncompressed JSONL after its .zst copy has been written."""
    jsonl_path = os.path.join(DATASETS_DIR, jsonl_filename)
    if os.path.exists(jsonl_path):
        os.remove(jsonl_path)
        logger.info(
            "Removed uncompressed %s (kept %s.zst)",
            jsonl_filename,
            jsonl_filename,
        )


_DUCKDB_TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def jsonl_has_records(filepath: str) -> bool:
    """Return True if a JSONL file exists and has at least one non-empty line."""
    if not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
        return False
    with open(filepath, "r", encoding="utf8") as handle:
        for line in handle:
            if line.strip():
                return True
    return False


def create_table_from_jsonl(conn, table_name: str, jsonl_path: str) -> int:
    """Create a DuckDB table from JSONL, preserving LIST, STRUCT, and scalar types.

    Uses DuckDB's native JSON reader (same inference as full.parquet) instead of
    routing nested values through pandas, which would collapse them to VARCHAR.
    """
    if not _DUCKDB_TABLE_NAME_RE.fullmatch(table_name):
        raise ValueError(f"Invalid DuckDB table name: {table_name}")
    if not jsonl_has_records(jsonl_path):
        logger.warning(
            "JSONL file is missing or empty, skipping table %s: %s",
            table_name,
            jsonl_path,
        )
        return 0

    conn.execute(f"DROP TABLE IF EXISTS {table_name}")
    conn.execute(
        f"""
        CREATE TABLE {table_name} AS
        SELECT * FROM read_json(
            ?,
            format='newline_delimited',
            auto_detect=true,
            union_by_name=true,
            sample_size=-1
        )
        """,
        [jsonl_path],
    )
    count = conn.execute(f"SELECT count(*) FROM {table_name}").fetchone()[0]
    logger.info("Created %s table with %d records", table_name, count)
    return count


def compress_jsonl(input_path, output_path, compression_level=19):
    """Compress JSONL file with zstandard compression"""
    input_file = os.path.join(DATASETS_DIR, input_path)
    output_file = os.path.join(DATASETS_DIR, output_path)
    
    # Get file size for progress bar
    input_size = os.path.getsize(input_file)
    
    cctx = zstd.ZstdCompressor(level=compression_level)
    with open(input_file, "rb") as ifh:
        with open(output_file, "wb") as ofh:
            with tqdm.tqdm(
                total=input_size,
                unit="B",
                unit_scale=True,
                desc=f"Compressing {os.path.basename(input_path)}",
            ) as pbar:
                compressor = cctx.stream_writer(ofh)
                while True:
                    chunk = ifh.read(8192)
                    if not chunk:
                        break
                    compressor.write(chunk)
                    pbar.update(len(chunk))
                compressor.flush(zstd.FLUSH_FRAME)
    logger.info(
        "Compressed %s to %s",
        os.path.basename(input_path),
        os.path.basename(output_path),
    )


def verify_both_formats_exist(jsonl_filename, require_uncompressed=True):
    """Verify that JSONL.zst exists, and optionally the uncompressed JSONL."""
    jsonl_path = os.path.join(DATASETS_DIR, jsonl_filename)
    jsonl_zst_path = os.path.join(DATASETS_DIR, jsonl_filename + ".zst")
    
    jsonl_exists = os.path.exists(jsonl_path)
    jsonl_zst_exists = os.path.exists(jsonl_zst_path)

    if require_uncompressed:
        if jsonl_exists and jsonl_zst_exists:
            logger.info(
                "Verified both formats exist: %s and %s",
                os.path.basename(jsonl_filename),
                os.path.basename(jsonl_filename + ".zst"),
            )
            return True
        missing = []
        if not jsonl_exists:
            missing.append(os.path.basename(jsonl_filename))
        if not jsonl_zst_exists:
            missing.append(os.path.basename(jsonl_filename + ".zst"))
        logger.warning(
            "Missing files for %s: %s",
            os.path.basename(jsonl_filename),
            ", ".join(missing),
        )
        return False

    if jsonl_zst_exists:
        logger.info(
            "Verified compressed export exists: %s",
            os.path.basename(jsonl_filename + ".zst"),
        )
        return True
    logger.warning(
        "Missing compressed export: %s",
        os.path.basename(jsonl_filename + ".zst"),
    )
    return False


def build_dataset(datapath, dataset_filename):
    # Collect all YAML files first
    all_files = []
    for root, dirs, files in os.walk(datapath):
        all_files.extend(
            [os.path.join(root, fi) for fi in files if fi.endswith(".yaml")]
        )
    
    out = open(os.path.join(DATASETS_DIR, dataset_filename), "w", encoding="utf8")
    validation_errors = []
    
    with tqdm.tqdm(
        total=len(all_files),
        desc=f"Building {os.path.basename(dataset_filename)}",
        unit="files",
    ) as pbar:
        for filename in all_files:
            f = open(filename, "r", encoding="utf8")
            data = yaml.load(f, Loader=Loader)
            f.close()
            
            # Skip records without id (invalid catalog entries)
            if not data or not data.get("id"):
                pbar.update(1)
                continue

            # Validate software profile if building software dataset
            if dataset_filename == "software.jsonl" and data:
                issues = validate_software_profile(data)
                if issues:
                    rel_path = os.path.relpath(filename, datapath)
                    for issue in issues:
                        issue["file_path"] = rel_path
                        issue["record_id"] = data.get("id", "unknown")
                        validation_errors.append(issue)
            
            out.write(json.dumps(data, ensure_ascii=False) + "\n")
            pbar.update(1)
    out.close()
    
    if validation_errors:
        logger.warning(f"Found {len(validation_errors)} validation issues in software profiles:")
        for error in validation_errors[:10]:  # Show first 10
            logger.warning(f"  {error.get('file_path')} ({error.get('record_id')}): {error.get('issue_type')} - {error.get('field')}")
        if len(validation_errors) > 10:
            logger.warning(f"  ... and {len(validation_errors) - 10} more issues")
    
    logger.info("Processed %d files", len(all_files))


def merge_datasets(list_datasets, result_file):
    # Count total lines for progress bar
    total_lines = 0
    for filename in list_datasets:
        filepath = os.path.join(DATASETS_DIR, filename)
        if os.path.exists(filepath):
            with open(filepath, "r", encoding="utf8") as f:
                total_lines += sum(1 for _ in f)
    
    out = open(os.path.join(DATASETS_DIR, result_file), "w", encoding="utf8")
    processed_lines = 0
    with tqdm.tqdm(
        total=total_lines,
        desc=f"Merging to {os.path.basename(result_file)}",
        unit="lines",
    ) as pbar:
        for filename in list_datasets:
            logger.info("adding %s", os.path.basename(filename).split(".", 1)[0])
            filepath = os.path.join(DATASETS_DIR, filename)
            if os.path.exists(filepath):
                f = open(filepath, "r", encoding="utf8")
                for line in f:
                    line = line.rstrip()
                    if not line:
                        pbar.update(1)
                        continue
                    try:
                        record = json.loads(line)
                        if record and record.get("id"):
                            out.write(line + "\n")
                            processed_lines += 1
                    except json.JSONDecodeError:
                        out.write(line + "\n")
                        processed_lines += 1
                    pbar.update(1)
                f.close()
    out.close()


@app.command()
def build(
    jsonld: bool = typer.Option(
        False,
        "--jsonld",
        help="Emit data/datasets/catalogs.jsonld with JSON-LD framing",
    ),
):
    """Build datasets as JSONL from entities as YAML"""
    logger.info("Started building software dataset")
    build_dataset(SOFTWARE_DIR, "software.jsonl")
    logger.info(
        "Finished building software dataset. File saved as %s",
        os.path.join(DATASETS_DIR, "software.jsonl"),
    )
    
    logger.info("Compressing software dataset")
    compress_jsonl("software.jsonl", "software.jsonl.zst")
    verify_both_formats_exist("software.jsonl")
    
    logger.info("Started building catalogs dataset")
    build_dataset(ROOT_DIR, "catalogs.jsonl")
    logger.info(
        "Finished building catalogs dataset; uncompressed catalogs.jsonl is a "
        "build intermediate and will not be kept in data/datasets"
    )
    
    logger.info("Compressing catalogs dataset")
    compress_jsonl("catalogs.jsonl", "catalogs.jsonl.zst")
    verify_both_formats_exist("catalogs.jsonl", require_uncompressed=False)
    
    logger.info("Started building scheduled dataset")
    build_dataset(SCHEDULED_DIR, "scheduled.jsonl")
    logger.info(
        "Finished building scheduled dataset. File saved as %s",
        os.path.join(DATASETS_DIR, "scheduled.jsonl"),
    )
    
    logger.info("Compressing scheduled dataset")
    compress_jsonl("scheduled.jsonl", "scheduled.jsonl.zst")
    verify_both_formats_exist("scheduled.jsonl")
    
    merge_datasets(["catalogs.jsonl", "scheduled.jsonl"], "full.jsonl")
    logger.info(
        "Merged datasets %s as %s",
        ",".join(["catalogs.jsonl", "scheduled.jsonl"]),
        "full.jsonl",
    )
    
    logger.info("Compressing full dataset")
    compress_jsonl("full.jsonl", "full.jsonl.zst")
    verify_both_formats_exist("full.jsonl")
    
    # Build DuckDB database with native LIST/STRUCT types (same inference as Parquet)
    db_path = os.path.join(DATASETS_DIR, "datasets.duckdb")
    logger.info("Building DuckDB database at %s", db_path)

    for leftover in (db_path, db_path + ".wal"):
        if os.path.exists(leftover):
            os.remove(leftover)

    conn = duckdb.connect(db_path)

    full_jsonl_path = os.path.join(DATASETS_DIR, "full.jsonl")
    logger.info("Creating catalogs table from full.jsonl")
    catalog_count = create_table_from_jsonl(conn, "catalogs", full_jsonl_path)

    software_jsonl_path = os.path.join(DATASETS_DIR, "software.jsonl")
    logger.info("Creating software table from software.jsonl")
    create_table_from_jsonl(conn, "software", software_jsonl_path)

    parquet_path = os.path.join(DATASETS_DIR, "full.parquet")
    if catalog_count:
        logger.info("Building final parquet file %s", parquet_path)
        conn.execute(
            "COPY catalogs TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",
            [parquet_path],
        )
    else:
        logger.warning("Skipping parquet export; catalogs table was not created")

    conn.close()
    logger.info("DuckDB database created successfully at %s", db_path)

    if jsonld:
        from jsonld_export import export_catalogs_jsonld

        exported = export_catalogs_jsonld()
        logger.info(
            "Exported %d catalog records to %s",
            exported,
            os.path.join(DATASETS_DIR, "catalogs.jsonld"),
        )

    # catalogs.jsonl (~61MB) exceeds GitHub's practical file-size limit;
    # keep only the compressed catalogs.jsonl.zst snapshot.
    remove_uncompressed_jsonl("catalogs.jsonl")


@app.command()
def report():
    """Report incomplete data per set"""
    data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    typer.echo("")
    for d in data:
        irep = []
        if "name" not in d.keys():
            irep.append("no name")
        if "countries" not in d.keys():
            irep.append("no countries")
        if "tags" not in d.keys():
            irep.append("no tags")
        if "software" not in d.keys():
            irep.append("no software")
        if "langs" not in d.keys():
            irep.append("no langs")
        if "owner_name" not in d.keys():
            irep.append("no owner name")
        if len(irep) > 0:
            logger.warning("%s / %s", d["id"], d["name"] if "name" in d.keys() else "")
            for r in irep:
                logger.warning("- %s", r)


@app.command()
def export(output="export.csv"):
    """Export to CSV"""
    data = load_dataset_jsonl("catalogs.jsonl")
    typer.echo("")
    items = []
    for record in data:
        item = {}
        for k in [
            "api_status",
            "catalog_type",
            "id",
            "link",
            "name",
            "status",
            "api",
            "catalog_export",
        ]:
            item[k] = record[k] if k in record.keys() else ""

        for k in ["type", "link", "name"]:
            item["owner_" + k] = (
                record["owner"][k] if k in record["owner"].keys() else ""
            )
        item["owner_country_id"] = record["owner"]["location"]["country"]["id"]
        item["software_id"] = record["software"]["id"]

        for k in ["access_mode", "content_types", "langs", "tags"]:
            item[k] = ",".join(record[k]) if k in record.keys() else ""

        countries_ids = []
        for location in record["coverage"]:
            cid = str(location["location"]["country"]["id"])
            if cid not in countries_ids:
                countries_ids.append(cid)
        item["coverage_countries"] = ",".join(countries_ids)
        items.append(item)
    outfile = open(output, "w", encoding="utf8")
    writer = csv.DictWriter(
        outfile,
        fieldnames=[
            "id",
            "link",
            "name",
            "owner_name",
            "catalog_type",
            "owner_type",
            "software_id",
            "langs",
            "content_types",
            "access_mode",
            "owner_country_id",
            "coverage_countries",
            "tags",
            "status",
            "api",
            "owner_link",
            "catalog_export",
            "api_status",
        ],
        delimiter="\t",
    )
    writer.writeheader()
    writer.writerows(items)
    outfile.close()
    typer.echo("Wrote %s" % (output))


@app.command()
def stats(output="country_software.csv"):
    """Generates statistics tables"""
    data = load_dataset_jsonl("catalogs.jsonl")
    typer.echo("")
    items = []
    countries = []
    software = []
    for record in data:
        if "coverage" in record.keys():
            for loc_rec in record["coverage"]:
                country = loc_rec["location"]["country"]
                if country["name"] not in countries:
                    countries.append(country["name"])
        if "software" in record.keys():
            if record["software"]["name"] not in software:
                software.append(record["software"]["name"])
    countries.sort()
    software.sort()
    matrix = {}
    for country in countries:
        matrix[country] = {"country": country}
        for soft in software:
            matrix[country][soft] = 0
    for record in data:
        if "coverage" in record.keys():
            for loc_rec in record["coverage"]:
                country = loc_rec["location"]["country"]
                if "software" in record.keys():
                    matrix[country["name"]][record["software"]["name"]] += 1
    results = matrix.values()
    outfile = open(output, "w", encoding="utf8")
    fieldnames = [
        "country",
    ]
    fieldnames.extend(software)
    logger.debug("Fieldnames: %s", fieldnames)
    writer = csv.DictWriter(outfile, fieldnames=fieldnames, delimiter="\t")
    writer.writeheader()
    writer.writerows(results)
    outfile.close()
    typer.echo("Wrote %s" % (output))


UID_NUMERIC_WIDTH = 8
UID_NUMERIC_MAX = 10 ** UID_NUMERIC_WIDTH - 1
# Legacy block: cdi99990001 was hand-set on one record in July 2026 (commit
# 6683c18ea9), and max+1 then handed out cdi99990002-cdi99999999. Those uids
# stay as they are. The allocator ignores the block when it looks for the
# highest uid and never allocates inside it.
UID_LEGACY_BLOCK_START = 99_990_001
# Highest uid number ever assigned, per prefix. Every assign path reads it and
# raises it after writing, so a uid survives the deletion of its record and the
# rebuild of the exports.
UID_HIGH_WATER_FILE = os.path.join(_REPO_ROOT, "data", "reference", "uid_high_water.yaml")
_UID_PARTS_RE = re.compile(r"^([a-z]+)(\d{%d})$" % UID_NUMERIC_WIDTH)
_UID_LINE_RE = re.compile(r"^uid:\s*\S+.*$", re.MULTILINE)


def _valid_uid_number(uid, prefix):
    """Return the numeric part of a valid prefix+8-digit UID, else None."""
    if not uid or not isinstance(uid, str):
        return None
    pattern = rf"^{re.escape(prefix)}\d{{{UID_NUMERIC_WIDTH}}}$"
    if not re.match(pattern, uid):
        return None
    return int(uid[len(prefix) :])


def _format_uid(prefix, num):
    """Format an 8-digit UID; refuse numbers that would overflow the width."""
    if num < 0 or num > UID_NUMERIC_MAX:
        raise ValueError(
            f"UID number {num} does not fit {UID_NUMERIC_WIDTH} digits"
        )
    return f"{prefix}{num:0{UID_NUMERIC_WIDTH}d}"


def _next_available_uid_numbers(used, count):
    """Allocate `count` UID numbers after the highest used one (max+1).

    Numbers in the legacy block (>= UID_LEGACY_BLOCK_START) do not count as the
    highest. Gaps are never filled: a gap can be the uid of a deleted record,
    and downstream consumers join on uid.
    """
    if count <= 0:
        return []
    highest = max(
        (number for number in used if number < UID_LEGACY_BLOCK_START), default=0
    )
    start = highest + 1
    if start + count > UID_LEGACY_BLOCK_START:
        raise RuntimeError(
            f"Cannot assign {count} UIDs after {highest}: the numbers would reach "
            f"the legacy block at {UID_LEGACY_BLOCK_START}"
        )
    return list(range(start, start + count))


def _load_uid_high_water():
    """Return {prefix: highest number ever assigned} from UID_HIGH_WATER_FILE."""
    try:
        with open(UID_HIGH_WATER_FILE, "r", encoding="utf8") as handle:
            data = yaml.load(handle, Loader=Loader) or {}
    except FileNotFoundError:
        return {}
    return {prefix: int(number) for prefix, number in data.items()}


def _read_uid_high_water(prefix):
    """Return the highest uid number ever assigned for prefix, or 0."""
    return _load_uid_high_water().get(prefix, 0)


def _raise_uid_high_water(assignments):
    """Raise the stored mark to the highest uid in assignments; never lower it."""
    data = _load_uid_high_water()
    changed = False
    for uid in assignments.values():
        match = _UID_PARTS_RE.match(uid)
        if not match:
            continue
        prefix, number = match.group(1), int(match.group(2))
        if number > data.get(prefix, 0):
            data[prefix] = number
            changed = True
    if not changed:
        return
    lines = [
        "# Highest uid number ever assigned, per prefix. Written by",
        "# `builder.py assign` and add-batch. Never lower these numbers.",
    ]
    lines += [f"{prefix}: {data[prefix]}" for prefix in sorted(data)]
    with open(UID_HIGH_WATER_FILE, "w", encoding="utf8") as handle:
        handle.write("\n".join(lines) + "\n")


def _upsert_uid_in_yaml(filepath, new_uid):
    """Replace or append the uid line without rewriting the rest of the file."""
    with open(filepath, "r", encoding="utf8") as handle:
        text = handle.read()
    if _UID_LINE_RE.search(text):
        text, replaced = re.subn(
            r"^uid:\s*\S+.*$", f"uid: {new_uid}", text, count=1, flags=re.MULTILINE
        )
        if replaced != 1:
            raise RuntimeError(f"Failed to replace uid in {filepath}")
    else:
        if text and not text.endswith("\n"):
            text += "\n"
        text += f"uid: {new_uid}\n"
    with open(filepath, "w", encoding="utf8") as handle:
        handle.write(text)


def assign_by_dir(prefix="cdi", dirpath=ROOT_DIR, dryrun=False, check_exports=True):
    files = _iter_yaml_files(dirpath)
    used = set()
    needs_assign = []
    for filepath in tqdm.tqdm(files):
        with open(filepath, "r", encoding="utf8") as handle:
            record = yaml.load(handle, Loader=Loader) or {}
        number = _valid_uid_number(record.get("uid"), prefix)
        if number is None:
            needs_assign.append(filepath)
        else:
            used.add(number)
    logger.info("Processed %d", len(files))
    if not needs_assign:
        return
    exported = _read_export_uids() if check_exports else None
    used |= _export_uid_numbers(prefix, exported)
    used.add(_read_uid_high_water(prefix))
    numbers = _next_available_uid_numbers(used, len(needs_assign))
    assignments = {
        filepath: _format_uid(prefix, number)
        for filepath, number in zip(needs_assign, numbers)
    }
    if check_exports:
        _raise_on_export_collisions(list(assignments.values()), exported)
    _write_uid_assignments(assignments, dryrun=dryrun)


def _git_changed_yaml_files(repo_root=None):
    """Return changed (untracked/modified/added/renamed) YAML files under
    data/entities and data/scheduled, per `git status --porcelain`."""
    import subprocess

    root = repo_root or _REPO_ROOT
    try:
        result = subprocess.run(
            [
                "git",
                "status",
                "--porcelain",
                "--untracked-files=all",  # list files inside new folders
                "--",
                "data/entities",
                "data/scheduled",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except Exception as exc:
        raise ValueError(f"git status --porcelain failed: {exc}")
    files = []
    for line in result.stdout.splitlines():
        if len(line) < 4:
            continue
        path_part = line[3:]
        if " -> " in path_part:  # renamed: take the new path
            path_part = path_part.split(" -> ", 1)[1]
        path_part = path_part.strip().strip('"')
        if not path_part.endswith(".yaml"):
            continue
        if not (
            path_part.startswith("data/entities/")
            or path_part.startswith("data/scheduled/")
        ):
            continue
        full_path = os.path.join(root, path_part)
        if os.path.exists(full_path):
            files.append(full_path)
    return sorted(set(files))


def _git_yaml_files_since(ref, repo_root=None):
    """Return YAML files under data/entities and data/scheduled that were added,
    copied, modified or renamed between `ref` and HEAD (`git diff ref...HEAD`).

    Deleted files are skipped. Used by CI to validate only the files a pull
    request touches.
    """
    root = repo_root or _REPO_ROOT
    try:
        result = subprocess.run(
            [
                "git",
                "diff",
                "--name-only",
                "--diff-filter=ACMR",
                f"{ref}...HEAD",
                "--",
                "data/entities",
                "data/scheduled",
            ],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except Exception as exc:
        raise ValueError(f"git diff {ref}...HEAD failed: {exc}")
    files = []
    for line in result.stdout.splitlines():
        path_part = line.strip().strip('"')
        if not path_part.endswith(".yaml"):
            continue
        full_path = os.path.join(root, path_part)
        if os.path.exists(full_path):
            files.append(full_path)
    return sorted(set(files))


def _read_export_uids():
    """Return {uid: record_id} for every record in the dataset exports.

    Reads datasets.duckdb read-only; falls back to full.parquet on lock.
    Returns None when no export exists.
    """
    import duckdb

    db_path = os.path.join(DATASETS_DIR, "datasets.duckdb")
    parquet_path = os.path.join(DATASETS_DIR, "full.parquet")
    if os.path.exists(db_path):
        try:
            con = duckdb.connect(db_path, read_only=True)
            try:
                rows = con.execute("SELECT uid, id FROM catalogs").fetchall()
            finally:
                con.close()
            return {uid: rid for uid, rid in rows if uid}
        except Exception as exc:
            logger.warning("DuckDB export unreadable (%s); falling back to parquet", exc)
    if os.path.exists(parquet_path):
        con = duckdb.connect(":memory:")
        try:
            rows = con.execute(
                "SELECT uid, id FROM read_parquet(?)", [parquet_path]
            ).fetchall()
        finally:
            con.close()
        return {uid: rid for uid, rid in rows if uid}
    return None


def _export_uid_numbers(prefix, exported):
    """Return the uid numbers with this prefix in exported ({uid: id} or None).

    Allocation counts them as used, so the uid of a record deleted since the
    last build is not handed out again.
    """
    numbers = set()
    for uid in exported or {}:
        number = _valid_uid_number(uid, prefix)
        if number is not None:
            numbers.add(number)
    return numbers


def _raise_on_export_collisions(uids, exported):
    """Fail loudly when a to-be-assigned uid is already in the exports.

    exported is the {uid: id} map from _read_export_uids(), or None when no
    export exists. Allocation already counts export uids as used, so this is
    an assertion that catches a bug before any file is written.
    """
    if exported is None:
        logger.warning("Dataset exports not found; skipping UID collision cross-check")
        return
    collisions = {uid: exported[uid] for uid in uids if uid in exported}
    if collisions:
        details = ", ".join(
            f"{uid} (export id: {rid})" for uid, rid in sorted(collisions.items())
        )
        raise ValueError(
            f"UID collision with dataset exports: {details}. No files were written."
        )


def assign_new(dryrun=False):
    """Incremental assign: only git-changed YAML files, with export collision check.

    Files under data/entities get cdi######## UIDs; data/scheduled gets temp########.
    Next free numbers come from a fast uid-line scan of the full tree (no YAML parse).
    Returns {filepath: uid}.
    """
    files = _git_changed_yaml_files()
    if not files:
        typer.echo("No changed YAML files under data/entities or data/scheduled")
        return {}

    root = os.path.abspath(_REPO_ROOT)
    entities_prefix = os.path.join(root, "data", "entities") + os.sep
    scheduled_prefix = os.path.join(root, "data", "scheduled") + os.sep
    entity_files = [f for f in files if os.path.abspath(f).startswith(entities_prefix)]
    scheduled_files = [f for f in files if os.path.abspath(f).startswith(scheduled_prefix)]

    exported = _read_export_uids()
    all_assignments = {}
    for prefix, group, scan_dir in (
        ("cdi", entity_files, ROOT_DIR),
        ("temp", scheduled_files, SCHEDULED_DIR),
    ):
        if not group:
            continue
        used = _collect_used_uid_numbers([scan_dir], prefix)
        used |= _export_uid_numbers(prefix, exported)
        all_assignments.update(_compute_uid_assignments(group, prefix, used))

    if not all_assignments:
        typer.echo("All changed files already have valid UIDs")
        return {}

    _raise_on_export_collisions(list(all_assignments.values()), exported)
    _write_uid_assignments(all_assignments, dryrun=dryrun)
    typer.echo(f"Assigned {len(all_assignments)} UIDs to changed files")
    return all_assignments


@app.command()
def assign(
    dryrun: bool = typer.Option(False, "--dryrun", help="Log the UIDs that would be written without touching files"),
    mode="entries",
    new: bool = typer.Option(False, "--new", help="Only scan git-changed YAML files (untracked/modified) under data/entities and data/scheduled"),
):
    """Assign unique identifier to each data catalog entry"""
    if new:
        try:
            assign_new(dryrun=dryrun)
        except (ValueError, RuntimeError) as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1)
        return
    try:
        if mode == "entries":
            assign_by_dir("cdi", ROOT_DIR, dryrun=dryrun)
        else:
            assign_by_dir("temp", SCHEDULED_DIR, dryrun=dryrun)
    except (ValueError, RuntimeError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Record update tooling (set-field / enrich-batch)
# ---------------------------------------------------------------------------

_CATALOG_VALIDATOR_CACHE = None
_RECORD_ID_RE = re.compile(r"^[a-z0-9]+$")


def get_catalog_validator():
    """Strict Cerberus validator for existing records (uid required)."""
    global _CATALOG_VALIDATOR_CACHE
    if _CATALOG_VALIDATOR_CACHE is None:
        from cerberus import Validator

        schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "catalog.json")
        with open(schema_file, "r", encoding="utf8") as f:
            schema = json.load(f)
        _CATALOG_VALIDATOR_CACHE = Validator(schema)
    return _CATALOG_VALIDATOR_CACHE


def _build_record_file_index():
    """Map record id -> YAML path across entities and scheduled (filename walk only).

    Entities win over scheduled on id conflicts.
    """
    index = {}
    for base in (SCHEDULED_DIR, ROOT_DIR):
        if not os.path.exists(base):
            continue
        for filepath in _iter_yaml_files(base):
            index[os.path.splitext(os.path.basename(filepath))[0]] = filepath
    return index


def _parse_scalar(value):
    """Parse a CLI --value string with YAML scalar rules (true->bool, 30->int, [a, b]->list)."""
    return yaml.safe_load(value)


def _set_dotted(record, path, value, append=False):
    """Set a dotted path on a record dict, creating intermediate dicts.

    Refuses uid/id (dedicated commands own those). --append appends to lists.
    """
    parts = path.split(".")
    if len(parts) < 1 or any(not p for p in parts):
        raise ValueError(f"Invalid path '{path}'")
    if parts[0] in ("uid", "id"):
        raise ValueError("Refusing to modify 'uid' or 'id' (dedicated commands own those)")
    node = record
    for part in parts[:-1]:
        nxt = node.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            node[part] = nxt
        node = nxt
    leaf = parts[-1]
    if append:
        cur = node.get(leaf)
        if cur is None:
            node[leaf] = [value]
        elif isinstance(cur, list):
            cur.append(value)
        else:
            raise ValueError(f"--append on non-list field '{path}'")
    else:
        node[leaf] = value


def _deep_merge(existing, updates):
    """Recursively merge an updates dict into an existing dict (in place)."""
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(existing.get(key), dict):
            _deep_merge(existing[key], value)
        else:
            existing[key] = value
    return existing


def _short(value, limit=60):
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _diff_summary(before, after):
    """List of 'field: old -> new' lines for changed top-level fields."""
    lines = []
    for key in sorted(set(before) | set(after)):
        old = before.get(key, "<absent>")
        new = after.get(key, "<absent>")
        if old != new:
            lines.append(f"    {key}: {_short(old)} -> {_short(new)}")
    return lines


def _load_record_file(filepath):
    with open(filepath, "r", encoding="utf8") as f:
        record = yaml.load(f, Loader=Loader)
    if not isinstance(record, dict):
        raise ValueError(f"{filepath} is not a valid record")
    return record


def _write_record_file(filepath, record):
    with open(filepath, "w", encoding="utf8") as f:
        f.write(yaml.safe_dump(record, sort_keys=False, allow_unicode=True))


@app.command("set-field")
def set_field(
    record_id: str = typer.Option(..., "--id", help="Record id (filename stem)"),
    path: str = typer.Option(..., "--path", help="Dotted field path, e.g. properties.is_national"),
    value: str = typer.Option(..., "--value", help="YAML scalar: true, 30, [a, b], or plain string"),
    append: bool = typer.Option(False, "--append", help="Append to a list field instead of replacing"),
):
    """Set one field on one record, re-validating against the schema before saving."""
    try:
        if not _RECORD_ID_RE.match(record_id):
            raise ValueError(f"Invalid record id '{record_id}' (lowercase letters/digits only)")
        filepath = _build_record_file_index().get(record_id)
        if not filepath:
            raise ValueError(f"Record '{record_id}' not found in entities or scheduled")
        record = _load_record_file(filepath)
        parsed = _parse_scalar(value)
        _set_dotted(record, path, parsed, append=append)
        v = get_catalog_validator()
        if not v.validate(record):
            raise ValueError(
                f"Update would make record invalid: {dict(v.errors)}. File unchanged."
            )
        _write_record_file(filepath, record)
        typer.echo(f"Updated {record_id}: {path} = {_short(parsed)}")
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)


@app.command("enrich-batch")
def enrich_batch(
    filename: str = typer.Argument(..., help="JSONL manifest: {id, set: {path: value}} or {id, merge: {...}}"),
    write: bool = typer.Option(False, "--write", help="Apply updates (default is dry-run)"),
):
    """Bulk-update records from a JSONL manifest. Dry-run by default."""
    if not os.path.exists(filename):
        typer.echo(f"File {filename} not exists", err=True)
        raise typer.Exit(1)

    rows = []
    with open(filename, "r", encoding="utf8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                typer.echo(f"  [invalid] line {lineno}: not JSON ({e})")
                continue
            rows.append((lineno, row))

    index = _build_record_file_index()
    v = get_catalog_validator()
    updated = unchanged = skipped = invalid = 0

    for lineno, row in rows:
        rid = row.get("id") if isinstance(row, dict) else None
        filepath = index.get(rid) if rid else None
        if not filepath:
            skipped += 1
            typer.echo(f"  [skip] line {lineno}: unknown id '{rid}'")
            continue
        if not row.get("set") and not row.get("merge"):
            invalid += 1
            typer.echo(f"  [invalid] {rid}: row needs 'set' or 'merge'")
            continue
        if row.get("merge") and {"uid", "id"} & set(row["merge"]):
            invalid += 1
            typer.echo(f"  [invalid] {rid}: merge may not touch 'uid' or 'id'")
            continue

        record = _load_record_file(filepath)
        before = copy.deepcopy(record)
        try:
            for path, value in (row.get("set") or {}).items():
                _set_dotted(record, path, value)
            if row.get("merge"):
                _deep_merge(record, row["merge"])
        except ValueError as e:
            invalid += 1
            typer.echo(f"  [invalid] {rid}: {e}")
            continue

        diff = _diff_summary(before, record)
        if not diff:
            unchanged += 1
            typer.echo(f"  [unchanged] {rid}")
            continue
        if not v.validate(record):
            invalid += 1
            typer.echo(f"  [invalid] {rid}: {dict(v.errors)}")
            continue

        if write:
            _write_record_file(filepath, record)
            typer.echo(f"  [updated] {rid}")
        else:
            typer.echo(f"  [would update] {rid}")
        for line in diff:
            typer.echo(line)
        updated += 1

    mode = "updated" if write else "would update"
    typer.echo(
        f"\n{mode}: {updated}, unchanged: {unchanged}, "
        f"skipped (unknown id): {skipped}, invalid: {invalid}"
    )
    if not write and updated:
        typer.echo("Dry-run: re-run with --write to apply")


# ---------------------------------------------------------------------------
# Schema introspection (schema-values)
# ---------------------------------------------------------------------------

SCHEMA_VALUE_FIELDS = [
    "catalog_type",
    "status",
    "access_mode",
    "owner.type",
    "langs",
    "owner.location.subregion",
    "software.id",
]


def _schema_allowed_values(field):
    """Allowed values for a top-level schema enum field, or None if it has no enum."""
    schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "catalog.json")
    with open(schema_file, "r", encoding="utf8") as f:
        schema = json.load(f)
    spec = schema.get(field)
    if not isinstance(spec, dict):
        return None
    if "allowed" in spec:
        return list(spec["allowed"])
    inner = spec.get("schema")
    if isinstance(inner, dict) and "allowed" in inner:
        return list(inner["allowed"])
    return None


@app.command("schema-values")
def schema_values(
    field: str = typer.Argument(..., help="Schema field, e.g. catalog_type or owner.type"),
    country: Optional[str] = typer.Option(
        None, "--country", help="Filter owner.location.subregion to one ISO alpha2 country"
    ),
):
    """Print allowed values for a schema field (schema enums + reference vocabularies)."""
    if field in ("catalog_type", "status", "access_mode"):
        for value in _schema_allowed_values(field) or []:
            typer.echo(value)
    elif field == "owner.type":
        canonical, synonyms = load_owner_type_vocabulary()
        for value in sorted(canonical):
            typer.echo(value)
        if synonyms:
            typer.echo("\nSynonyms (canonicalized on write):")
            for syn, canon in sorted(synonyms.items()):
                typer.echo(f"  {syn} -> {canon}")
    elif field == "langs":
        for code, name in sorted(load_langs_reference().items()):
            typer.echo(f"{code}\t{name}")
    elif field == "owner.location.subregion":
        names = load_subregion_names()
        prefix = f"{country.upper()}-" if country else None
        for code in sorted(names):
            if prefix and not code.startswith(prefix):
                continue
            typer.echo(f"{code}\t{names[code]}")
    elif field == "software.id":
        for sid in sorted(get_software_map()):
            typer.echo(sid)
    else:
        typer.echo(
            f"Unknown field '{field}'. Supported fields: {', '.join(SCHEMA_VALUE_FIELDS)}",
            err=True,
        )
        raise typer.Exit(1)


@app.command()
def validate():
    """Validates the built JSONL export (full.jsonl) against the Cerberus catalog schema."""
    from cerberus import Validator

    schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "catalog.json")
    f = open(schema_file, "r", encoding="utf8")
    schema = json.load(f)
    f.close()
    records = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    typer.echo("Loaded %d data catalog records" % (len(records)))

    v = Validator(schema)
    errors = []
    total = 0
    valid = 0
    for d in records:
        if d:
            total += 1
            try:
                if v.validate(d, schema):
                    valid += 1
                else:
                    errors.append((d.get("id", "unknown"), dict(v.errors)))
            except Exception as e:
                errors.append((d.get("id", "unknown"), {"_exception": str(e)}))

    typer.echo("Validation complete:")
    typer.echo("  Total: %d" % total)
    typer.echo("  Valid: %d" % valid)
    typer.echo("  Errors: %d" % len(errors))

    if errors:
        typer.echo("\nErrors found:")
        for record_id, err in errors:
            logger.error("%s: %s", record_id, err)
        raise typer.Exit(1)
    typer.echo("\nAll records valid!")


def _validate_yaml_files(filenames: List[str], schema: dict, v) -> tuple:
    """Validate a list of YAML files. Returns (errors, total, valid)."""
    errors = []
    total = 0
    valid = 0
    for filename in filenames:
        total += 1
        try:
            f = open(filename, "r", encoding="utf8")
            record = yaml.load(f, Loader=Loader)
            f.close()

            if record is None:
                errors.append((filename, "File is empty or invalid YAML"))
                continue

            if not v.validate(record, schema):
                record_id = record.get("id", "unknown")
                errors.append((filename, f"{record_id}: {str(v.errors)}"))
            else:
                valid += 1
        except yaml.YAMLError as e:
            errors.append((filename, f"YAML parsing error: {str(e)}"))
        except Exception as e:
            record_id = "unknown"
            try:
                f = open(filename, "r", encoding="utf8")
                record = yaml.load(f, Loader=Loader)
                f.close()
                if record:
                    record_id = record.get("id", "unknown")
            except Exception:
                pass
            errors.append((filename, f"{record_id}: {str(e)}"))
    return errors, total, valid


# Below this many files, validation stays in-process: starting worker
# processes costs more than it saves.
_PARALLEL_VALIDATION_MIN_FILES = 500
# Smallest batch handed to one worker process.
_VALIDATION_MIN_CHUNK = 100

_WORKER_SCHEMA = None
_WORKER_VALIDATOR = None


def _init_validation_worker(schema: dict) -> None:
    """Build one Cerberus validator per worker process."""
    global _WORKER_SCHEMA, _WORKER_VALIDATOR
    from cerberus import Validator

    _WORKER_SCHEMA = schema
    _WORKER_VALIDATOR = Validator(schema)


def _validate_yaml_chunk(filenames: List[str]) -> tuple:
    return _validate_yaml_files(filenames, _WORKER_SCHEMA, _WORKER_VALIDATOR)


def _validate_yaml_files_parallel(
    filenames: List[str], schema: dict, v, workers: int = 0
) -> tuple:
    """Validate YAML files across worker processes. Returns (errors, total, valid).

    workers <= 0 uses every CPU. Small batches and workers == 1 run in-process
    with the given validator. Errors keep the order of `filenames`.
    """
    if workers <= 0:
        workers = os.cpu_count() or 1
    if workers == 1 or len(filenames) < _PARALLEL_VALIDATION_MIN_FILES:
        return _validate_yaml_files(filenames, schema, v)

    from concurrent.futures import ProcessPoolExecutor

    chunk_size = max(_VALIDATION_MIN_CHUNK, len(filenames) // (workers * 4))
    chunks = [filenames[i : i + chunk_size] for i in range(0, len(filenames), chunk_size)]
    errors = []
    total = 0
    valid = 0
    with ProcessPoolExecutor(
        max_workers=workers,
        initializer=_init_validation_worker,
        initargs=(schema,),
    ) as pool:
        for chunk_errors, chunk_total, chunk_valid in pool.map(_validate_yaml_chunk, chunks):
            errors.extend(chunk_errors)
            total += chunk_total
            valid += chunk_valid
    return errors, total, valid


def run_validate_yaml(
    file: Optional[str] = None,
    id: Optional[str] = None,
    changed: bool = False,
    since: Optional[str] = None,
    workers: int = 0,
) -> int:
    """Validate YAML files against the Cerberus schema. Returns 0 when all files
    are valid and 1 otherwise. Without file, id, changed or since, validates all
    entities."""
    from cerberus import Validator

    selectors = sum(
        [file is not None, id is not None, bool(changed), since is not None]
    )
    if selectors > 1:
        typer.echo(
            "Error: --file, --id, --changed and --since cannot be combined", err=True
        )
        raise typer.Exit(1)

    schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "catalog.json")
    f = open(schema_file, "r", encoding="utf8")
    schema = json.load(f)
    f.close()

    v = Validator(schema)
    errors = []
    total = 0
    valid = 0

    if changed or since is not None:
        try:
            if since is not None:
                filenames = _git_yaml_files_since(since)
            else:
                filenames = _git_changed_yaml_files()
        except ValueError as e:
            typer.echo(f"Error: {e}", err=True)
            raise typer.Exit(1)
        if not filenames:
            typer.echo("No changed YAML files under data/entities or data/scheduled")
            return 0
        typer.echo(f"Validating {len(filenames)} changed YAML files")
        errors, total, valid = _validate_yaml_files_parallel(filenames, schema, v, workers)
    elif file is not None:
        # Single file path
        path = os.path.normpath(file)
        if not os.path.isabs(path):
            path = os.path.join(_REPO_ROOT, path)
        if not os.path.exists(path):
            typer.echo(f"Error: File not found: {path}", err=True)
            raise typer.Exit(1)
        if not path.endswith(".yaml"):
            typer.echo(f"Error: File must be a YAML file: {path}", err=True)
            raise typer.Exit(1)
        typer.echo(f"Validating single file: {path}")
        filenames = [path]
        errors, total, valid = _validate_yaml_files(filenames, schema, v)
    elif id is not None:
        # Find by catalog ID
        pattern = os.path.join("**", f"{id}.yaml")
        candidates = []
        for base in [ROOT_DIR, SCHEDULED_DIR]:
            if os.path.exists(base):
                for match in glob.glob(os.path.join(base, pattern), recursive=True):
                    candidates.append(match)
        if not candidates:
            typer.echo(f"Error: No YAML file found for id '{id}' in entities or scheduled", err=True)
            raise typer.Exit(1)
        if len(candidates) > 1:
            typer.echo(f"Found {len(candidates)} files for id '{id}', validating all")
        typer.echo(f"Validating: {', '.join(candidates)}")
        filenames = candidates
        errors, total, valid = _validate_yaml_files(filenames, schema, v)
    else:
        # All entities
        typer.echo("Validating YAML files in entities directory...")
        filenames = []
        for root, dirs, files in tqdm.tqdm(os.walk(ROOT_DIR)):
            filenames.extend(
                os.path.join(root, fi) for fi in files if fi.endswith(".yaml")
            )
        filenames.sort()
        errors, total, valid = _validate_yaml_files_parallel(filenames, schema, v, workers)
        filenames = None  # full run: report every duplicate uid in the tree

    uid_errors = _duplicate_uid_errors(filenames)
    errors.extend(uid_errors)
    key_errors = _repeated_key_errors(filenames)
    errors.extend(key_errors)

    typer.echo(f"\nValidation complete:")
    typer.echo(f"  Total files: {total}")
    typer.echo(f"  Valid: {valid}")
    typer.echo(f"  Duplicate uids: {len(uid_errors)}")
    typer.echo(f"  Repeated keys: {len(key_errors)}")
    typer.echo(f"  Errors: {len(errors)}")

    if errors:
        typer.echo("\nErrors found:")
        for filename, error in errors:
            rel_path = os.path.relpath(filename, _REPO_ROOT)
            logger.error("%s: %s", rel_path, error)
        return 1
    else:
        typer.echo("\nAll files are valid!")
        return 0


@app.command()
def validate_yaml(
    file: Optional[str] = typer.Option(
        None,
        "--file", "-f",
        help="Path to a single YAML file to validate",
        path_type=str,
    ),
    id: Optional[str] = typer.Option(
        None,
        "--id", "-i",
        help="Catalog ID to validate (finds {id}.yaml in entities and scheduled)",
    ),
    changed: bool = typer.Option(
        False,
        "--changed",
        help="Validate only git-changed YAML files (untracked/modified under data/entities and data/scheduled)",
    ),
    since: Optional[str] = typer.Option(
        None,
        "--since",
        help="Validate only YAML files changed between this git ref and HEAD (git diff REF...HEAD), e.g. origin/main",
    ),
    workers: int = typer.Option(
        0,
        "--workers", "-j",
        help="Worker processes for large batches (0 = all CPUs, 1 = no multiprocessing)",
    ),
):
    """Validates YAML files against Cerberus schema. Without --file, --id, --changed or --since, validates all entities. Exits 1 when any file is invalid."""
    code = run_validate_yaml(
        file=file, id=id, changed=changed, since=since, workers=workers
    )
    if code:
        # A returned int is ignored by Typer; exit non-zero so CI and callers fail.
        raise typer.Exit(code)


@app.command()
def add_legacy():
    """Adds all legacy catalogs"""

    scheduled_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    scheduled_list = []
    for row in scheduled_data:
        scheduled_list.append(row["id"])

    files = os.listdir(UNPROCESSED_DIR)
    for filename in files:
        if filename[-4:] != ".txt":
            continue
        software = filename[0:-4]
        f = open(os.path.join(UNPROCESSED_DIR, filename), "r", encoding="utf8")
        for l in f:
            url = l.rstrip()
            _add_single_entry(url, software, preloaded=scheduled_list)
        f.close()


def _add_single_entry(
    url,
    software,
    catalog_type="Open data portal",
    name=None,
    description=None,
    lang=None,
    country=None,
    owner_name=None,
    owner_link=None,
    owner_type=None,
    scheduled=True,
    force=False,
    preloaded=None,
    subregion=None,
    is_national=False,
    record_id=None,
    detect=True,
):
    """Create one catalog YAML from CLI/manifest input.

    Raises ValueError on invalid lang/subregion/owner-type/id or when the
    assembled record fails schema validation; nothing is written in that case.
    """
    if detect:
        from apidetect import detect_single

    # Huwise-based portals are OpenDataSoft; normalize for add/list and detection.
    if isinstance(software, str) and software.strip().lower() in SOFTWARE_NAME_ALIASES:
        software = SOFTWARE_NAME_ALIASES[software.strip().lower()]

    domain = urlparse(url).netloc.lower()
    if record_id is not None:
        record_id = record_id.strip().lower()
        if not re.match(r"^[a-z0-9]+$", record_id):
            raise ValueError(
                "Invalid id '%s': only lowercase letters and digits are allowed"
                % record_id
            )
    else:
        record_id = (
            domain.split(":", 1)[0].replace("_", "").replace("-", "").replace(".", "")
        )

    if record_id in preloaded:
        logger.info("URL %s already scheduled to be added", record_id)
        return

    software_data = load_jsonl(os.path.join(DATASETS_DIR, "software.jsonl"))
    software_map = {}
    for row in software_data:
        software_map[row["id"]] = row["name"]

    record = copy.deepcopy(ENTRY_TEMPLATE)
    record["id"] = record_id

    postfix = None
    has_location = False
    if country is not None:
        if country in COUNTRIES.keys():
            location = {
                "location": {"country": {"id": country, "name": COUNTRIES[country]}}
            }
            has_location = True

    if not has_location:
        postfix = domain.rsplit(".", 1)[-1].split(":", 1)[0]
        if postfix in DOMAIN_LOCATIONS.keys():
            location = copy.deepcopy(DOMAIN_LOCATIONS[postfix])
        else:
            location = copy.deepcopy(DEFAULT_LOCATION)

    country_id = location["location"]["country"]["id"]

    if subregion is not None:
        subregion_entry = validate_subregion(subregion, country_id)
        location["location"]["subregion"] = subregion_entry
        location["location"]["level"] = 30

    record["langs"] = []
    lang_codes = []
    if lang:
        lang_codes = [lang] if isinstance(lang, str) else list(lang)
    if lang_codes:
        record["langs"] = [resolve_lang_entry(code) for code in lang_codes]
    else:
        default_lang = default_lang_for_country(country_id)
        if default_lang is not None:
            record["langs"] = [default_lang]

    record["link"] = url
    record["name"] = domain if name is None else name
    if description is not None:
        record["description"] = description

    record["coverage"].append(copy.deepcopy(location))
    record["owner"].update(copy.deepcopy(location))
    if owner_name is not None:
        record["owner"]["name"] = owner_name
    if owner_link is not None:
        record["owner"]["link"] = owner_link
    if owner_type is not None:
        record["owner"]["type"] = canonical_owner_type(owner_type)
    if is_national:
        record.setdefault("properties", {})["is_national"] = True

    if software in MAP_SOFTWARE_OWNER_CATALOG_TYPE.keys():
        record["catalog_type"] = MAP_SOFTWARE_OWNER_CATALOG_TYPE[software]
    else:
        record["catalog_type"] = catalog_type
    if record["catalog_type"] == "Geoportal":
        record["content_types"].append("map_layer")
    if software in CUSTOM_SOFTWARE_KEYS:
        record["software"] = {"id": "custom", "name": "Custom software"}
    elif software in software_map.keys():
        record["software"] = {"id": software, "name": software_map[software]}
    else:
        record["software"] = {"id": software, "name": software.title()}
    validation_errors = validate_record_for_write(record)
    if validation_errors:
        raise ValueError(
            "Record '%s' failed schema validation: %s" % (record_id, validation_errors)
        )

    root_dir = SCHEDULED_DIR if scheduled else ROOT_DIR
    country_dir = os.path.join(root_dir, location["location"]["country"]["id"])
    if subregion is not None:
        country_dir = os.path.join(country_dir, subregion_entry["id"])
    if not os.path.exists(country_dir):
        os.makedirs(country_dir)
    subdir_name = (
        MAP_CATALOG_TYPE_SUBDIR[record["catalog_type"]]
        if record["catalog_type"] in MAP_CATALOG_TYPE_SUBDIR.keys()
        else "opendata"
    )
    subdir_dir = os.path.join(country_dir, subdir_name)
    if not os.path.exists(subdir_dir):
        os.makedirs(subdir_dir)
    filename = os.path.join(subdir_dir, record_id + ".yaml")
    if os.path.exists(filename) and not force:
        logger.info("Already processed and force not set")
        return None
    f = open(filename, "w", encoding="utf8")
    f.write(yaml.safe_dump(record, allow_unicode=True))
    f.close()
    logger.info("%s saved", record_id)
    if detect:
        detect_single(
            record_id,
            dryrun=False,
            mode="scheduled" if scheduled else "entries",
        )
    return filename


@app.command()
def add_single(
    url,
    software="custom",
    catalog_type="Open data portal",
    name=None,
    description=None,
    lang=None,
    country=None,
    owner_name=None,
    owner_link=None,
    owner_type=None,
    subregion: str = typer.Option(None, "--subregion", help="ISO 3166-2 subregion code (e.g. PT-11); routes the file to {CC}/{SUB}/ and sets level 30"),
    is_national: bool = typer.Option(False, "--is-national", help="Mark properties.is_national=true (official national catalog of its type only)"),
    record_id: str = typer.Option(None, "--id", help="Override the domain-derived record id (lowercase letters and digits)"),
    detect: bool = typer.Option(True, "--detect/--no-detect", help="Run the apidetect probe after writing (default) or skip it"),
    force: bool = typer.Option(False, "--force/--no-force", help="Overwrite an existing YAML file"),
    scheduled: bool = typer.Option(True, "--scheduled/--no-scheduled", help="Write under data/scheduled/ (default) or data/entities/"),
):
    """Adds data catalog to the scheduled list"""

    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    full_list = []
    for row in full_data:
        full_list.append(row["id"])
    try:
        _add_single_entry(
            url,
            software,
            catalog_type=catalog_type,
            name=name,
            description=description,
            lang=lang,
            country=country,
            owner_name=owner_name,
            owner_link=owner_link,
            owner_type=owner_type,
            scheduled=scheduled,
            force=force,
            preloaded=full_list,
            subregion=subregion,
            is_national=is_national,
            record_id=record_id,
            detect=detect,
        )
    except ValueError as e:
        logger.error("%s", e)
        raise typer.Exit(1)


@app.command()
def add_list(
    filename,
    software="custom",
    catalog_type="Open data portal",
    name=None,
    description=None,
    lang=None,
    country=None,
    owner_name=None,
    owner_link=None,
    owner_type=None,
):
    """Adds data catalog one by one from list to the scheduled list"""
    if not os.path.exists(filename):
        logger.error("File %s not exists", filename)
        return
    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    full_list = []
    for row in full_data:
        full_list.append(row["id"])
    f = open(filename, "r", encoding="utf8")
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            _add_single_entry(
                line,
                software,
                catalog_type=catalog_type,
                name=name,
                description=description,
                lang=lang,
                country=country,
                owner_name=owner_name,
                owner_link=owner_link,
                owner_type=owner_type,
                preloaded=full_list,
            )
        except ValueError as e:
            logger.error("Skipping %s: %s", line, e)
    f.close()


def _manifest_record_id(url, explicit_id=None):
    """Resolve the record id for a manifest row (same rules as _add_single_entry)."""
    if explicit_id:
        return explicit_id.strip().lower()
    domain = urlparse(url).netloc.lower()
    return domain.split(":", 1)[0].replace("_", "").replace("-", "").replace(".", "")


_UID_VALUE_RE = re.compile(r"^uid:\s*(\S+)", re.MULTILINE)


def _collect_used_uid_numbers(dirpaths, prefix):
    """Collect used UID numbers by scanning uid lines under dirpaths (no YAML parse)."""
    used = set()
    for dirpath in dirpaths:
        if not os.path.exists(dirpath):
            continue
        for filepath in _iter_yaml_files(dirpath):
            try:
                with open(filepath, "r", encoding="utf8") as handle:
                    text = handle.read()
            except OSError:
                continue
            match = _UID_VALUE_RE.search(text)
            if match:
                number = _valid_uid_number(match.group(1), prefix)
                if number is not None:
                    used.add(number)
    return used


def _read_uid_value(filepath):
    """Return the top-level uid value of a YAML file (uid-line scan), or None."""
    try:
        with open(filepath, "r", encoding="utf8") as handle:
            text = handle.read()
    except OSError:
        return None
    match = _UID_VALUE_RE.search(text)
    if not match:
        return None
    return match.group(1).strip("'\"") or None


def _collect_uid_paths(dirpaths):
    """Map uid value -> YAML paths under dirpaths (uid-line scan, no YAML parse)."""
    by_uid = defaultdict(list)
    for dirpath in dirpaths:
        if not os.path.exists(dirpath):
            continue
        for filepath in _iter_yaml_files(dirpath):
            uid = _read_uid_value(filepath)
            if uid:
                by_uid[uid].append(filepath)
    return by_uid


def _find_duplicate_uids(dirpaths):
    """Return {uid: [paths]} for uid values used by more than one YAML file."""
    return {
        uid: paths
        for uid, paths in _collect_uid_paths(dirpaths).items()
        if len(paths) > 1
    }


def _duplicate_uid_errors(filenames=None, dirpaths=None):
    """Return (filepath, message) errors for uids shared by more than one record.

    With filenames=None every duplicate in dirpaths is reported; otherwise only
    the given files are checked against the whole tree.
    """
    dirpaths = dirpaths or [ROOT_DIR, SCHEDULED_DIR]
    by_uid = _collect_uid_paths(dirpaths)
    if filenames is None:
        targets = [p for paths in by_uid.values() if len(paths) > 1 for p in paths]
    else:
        targets = filenames
    errors = []
    for filepath in targets:
        uid = _read_uid_value(filepath)
        if not uid:
            continue
        own = os.path.abspath(filepath)
        others = [p for p in by_uid.get(uid, []) if os.path.abspath(p) != own]
        if others:
            shared = ", ".join(
                os.path.relpath(p, _REPO_ROOT) for p in sorted(others)
            )
            errors.append((filepath, f"duplicate uid {uid} (also in: {shared})"))
    return errors


_TOP_LEVEL_KEY_RE = re.compile(r"^([A-Za-z_][\w-]*):", re.MULTILINE)


def _repeated_key_errors(filenames=None, dirpaths=None):
    """Return (filepath, message) errors for top-level keys written twice.

    PyYAML keeps the last value of a repeated key without a warning, while the
    uid-line scans read the first, so a repeated `uid:` makes them disagree.
    With filenames=None every YAML file under dirpaths is checked.
    """
    if filenames is None:
        filenames = []
        for dirpath in dirpaths or [ROOT_DIR, SCHEDULED_DIR]:
            if os.path.exists(dirpath):
                filenames.extend(_iter_yaml_files(dirpath))
    errors = []
    for filepath in filenames:
        try:
            with open(filepath, "r", encoding="utf8") as handle:
                text = handle.read()
        except OSError:
            continue
        key_lines = defaultdict(list)
        for lineno, line in enumerate(text.splitlines(), start=1):
            match = _TOP_LEVEL_KEY_RE.match(line)
            if match:
                key_lines[match.group(1)].append(lineno)
        for key, linenos in key_lines.items():
            if len(linenos) > 1:
                where = ", ".join(str(n) for n in linenos)
                errors.append(
                    (filepath, f"repeated top-level key '{key}' (lines {where})")
                )
    return errors


def _compute_uid_assignments(filepaths, prefix, used_numbers):
    """Compute {filepath: new_uid} for files lacking a valid uid. No writes."""
    used = set(used_numbers)
    used.add(_read_uid_high_water(prefix))
    needs_assign = []
    for filepath in filepaths:
        with open(filepath, "r", encoding="utf8") as handle:
            text = handle.read()
        match = _UID_VALUE_RE.search(text)
        number = _valid_uid_number(match.group(1), prefix) if match else None
        if number is None:
            needs_assign.append(filepath)
        else:
            used.add(number)
    if not needs_assign:
        return {}
    numbers = _next_available_uid_numbers(used, len(needs_assign))
    return {
        filepath: _format_uid(prefix, number)
        for filepath, number in zip(needs_assign, numbers)
    }


def _write_uid_assignments(assignments, dryrun=False):
    """Write computed uid assignments (or log them when dryrun)."""
    for filepath, new_uid in assignments.items():
        logger.info(
            "Wrote %s uid for %s",
            new_uid,
            os.path.basename(filepath).split(".", 1)[0],
        )
        if dryrun:
            continue
        _upsert_uid_in_yaml(filepath, new_uid)
    if not dryrun:
        _raise_uid_high_water(assignments)


def assign_uids_for_files(filepaths, prefix, used_numbers):
    """Assign UIDs to files lacking a valid one, given the global used-number set.

    Scoped alternative to assign_by_dir: allocation still respects every used
    number passed in, the uid high-water mark and the files themselves.
    """
    assignments = _compute_uid_assignments(filepaths, prefix, used_numbers)
    _write_uid_assignments(assignments)
    return assignments


def _add_batch_manifest(filename, scheduled=True, detect=False):
    """Ingest a JSONL manifest of catalog records. Returns a summary dict."""
    if not os.path.exists(filename):
        raise ValueError("File %s not exists" % filename)

    rows = []
    with open(filename, "r", encoding="utf8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                logger.error("Manifest line %d is not valid JSON: %s", lineno, e)
                continue
            if not isinstance(row, dict) or not row.get("url"):
                logger.error("Manifest line %d misses required 'url'", lineno)
                continue
            rows.append((lineno, row))

    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    existing_ids = set()
    existing_urls = {}
    existing_hosts = {}
    for row in full_data:
        rid = row.get("id")
        if rid:
            existing_ids.add(rid)
        link = row.get("link")
        if link:
            canon = canonicalize_url(link)
            if canon:
                existing_urls.setdefault(canon, rid)
            host = host_from_url(link)
            if host:
                existing_hosts.setdefault(host, rid)

    written_files = []
    written_count = 0
    skipped_dupes = []
    invalid_rows = []
    seen_ids = set()
    seen_urls = {}
    seen_hosts = {}

    for lineno, row in rows:
        url = row["url"]
        rid = _manifest_record_id(url, row.get("id"))
        canon = canonicalize_url(url)
        host = host_from_url(url)
        is_root_path = (urlparse(url).path or "") in ("", "/")

        dupe_of = None
        if canon and canon in existing_urls:
            dupe_of = existing_urls[canon]
        elif rid in existing_ids:
            dupe_of = rid
        elif is_root_path and host and host in existing_hosts:
            dupe_of = existing_hosts[host]
        elif canon and canon in seen_urls:
            dupe_of = seen_urls[canon]
        elif rid in seen_ids:
            dupe_of = rid
        elif is_root_path and host and host in seen_hosts:
            dupe_of = seen_hosts[host]
        if dupe_of is not None:
            skipped_dupes.append((rid, dupe_of))
            logger.info("Skipping duplicate %s (already %s)", rid, dupe_of)
            continue

        try:
            written = _add_single_entry(
                url,
                row.get("software", "custom"),
                catalog_type=row.get("catalog_type", "Open data portal"),
                name=row.get("name"),
                description=row.get("description"),
                lang=row.get("langs"),
                country=row.get("country"),
                owner_name=row.get("owner_name"),
                owner_link=row.get("owner_link"),
                owner_type=row.get("owner_type"),
                scheduled=scheduled,
                force=False,
                preloaded=existing_ids,
                subregion=row.get("subregion"),
                is_national=bool(row.get("is_national", False)),
                record_id=row.get("id"),
                detect=detect,
            )
        except ValueError as e:
            invalid_rows.append((lineno, rid, str(e)))
            logger.error("Invalid row %d (%s): %s", lineno, rid, e)
            continue

        if written is None:
            skipped_dupes.append((rid, rid))
            continue
        written_files.append(written)
        written_count += 1
        seen_ids.add(rid)
        if canon:
            seen_urls[canon] = rid
        if host:
            seen_hosts.setdefault(host, rid)

    assigned = {}
    if written_files:
        prefix = "temp" if scheduled else "cdi"
        used_numbers = set()
        for row in full_data:
            number = _valid_uid_number(row.get("uid"), prefix)
            if number is not None:
                used_numbers.add(number)
        root_dir = SCHEDULED_DIR if scheduled else ROOT_DIR
        used_numbers |= _collect_used_uid_numbers([root_dir], prefix)
        assigned = assign_uids_for_files(written_files, prefix, used_numbers)

    return {
        "written": written_count,
        "written_files": written_files,
        "skipped_dupes": skipped_dupes,
        "invalid_rows": invalid_rows,
        "assigned_uids": assigned,
    }


@app.command()
def add_batch(
    filename,
    scheduled: bool = typer.Option(True, "--scheduled/--no-scheduled", help="Write under data/scheduled/ (default) or data/entities/"),
    detect: bool = typer.Option(False, "--detect/--no-detect", help="Run apidetect probes for written records (default: no)"),
):
    """Adds data catalogs from a JSONL manifest, one record per line.

    Each row may set: url (required), name, software, catalog_type, country,
    subregion, owner_name, owner_type, owner_link, langs (list of codes),
    description, is_national, id. Exports are loaded once; duplicates are
    skipped; UIDs are assigned to all written records before exiting.
    """
    try:
        summary = _add_batch_manifest(filename, scheduled=scheduled, detect=detect)
    except ValueError as e:
        logger.error("%s", e)
        raise typer.Exit(1)

    typer.echo("\nBatch complete:")
    typer.echo(f"  Written: {summary['written']}")
    typer.echo(f"  Skipped duplicates: {len(summary['skipped_dupes'])}")
    for rid, dupe_of in summary["skipped_dupes"]:
        typer.echo(f"    - {rid} (existing: {dupe_of})")
    typer.echo(f"  Invalid rows: {len(summary['invalid_rows'])}")
    for lineno, rid, err in summary["invalid_rows"]:
        typer.echo(f"    - line {lineno} ({rid}): {err}")


@app.command()
def add_opendatasoft_catalog(filename):
    """Adds OpenDataSoft prepared data catalogs list"""
    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    full_list = []
    for row in full_data:
        full_list.append(row["id"])
    ods_data = load_jsonl(filename)
    for item in ods_data:
        lang = item["lang"].rsplit("/", 1)[-1].upper()
        try:
            _add_single_entry(
                item["website"],
                software="opendatasoft",
                name=item["title"],
                description=item["description"],
                lang=lang,
                preloaded=full_list,
            )
        except ValueError as e:
            logger.error("Skipping %s: %s", item["website"], e)


@app.command()
def add_socrata_catalog(filename):
    """Adds Socrata prepared data catalogs list"""
    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    full_list = []
    for row in full_data:
        full_list.append(row["id"])
    ods_data = load_jsonl(filename)
    for item in ods_data:
        lang = item["locale"].rsplit("/", 1)[-1].upper()
        try:
            _add_single_entry(
                item["website"],
                software="socrata",
                name=item["title"],
                lang=lang,
                preloaded=full_list,
            )
        except ValueError as e:
            logger.error("Skipping %s: %s", item["website"], e)


@app.command()
def add_arcgishub_catalog(
    filename,
    force: bool = typer.Option(False, "--force/--no-force", help="Overwrite existing YAML files"),
):
    """Adds ArcGIS Hub prepared data catalogs list"""
    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    full_list = []
    for row in full_data:
        full_list.append(row["id"])
    ods_data = load_jsonl(filename)
    for item in ods_data:
        if item["culture"] is not None:
            lang = (
                item["culture"].rsplit("-", 1)[0].upper()
                if item["culture"] != "zh-TW"
                else item["culture"]
            )
        else:
            lang = "EN"
        country = item["region"]
        if country == "WO":
            country = "US"
        try:
            _add_single_entry(
                item["website"],
                software="arcgishub",
                name=item["title"],
                description=item["description"],
                lang=lang,
                owner_name=item["owner_name"],
                country=country,
                force=force,
                scheduled=False,
                preloaded=full_list,
            )
        except ValueError as e:
            logger.error("Skipping %s: %s", item["website"], e)


SOFTWARE_MD_TEMPLATE = """---
sidebar_position: 1
position: 1
---
# %s


Type: %s
Website: %s

## Schema types

## API Endpoints

## Notes
"""

# Resolve docs path relative to script location (goes up to repo root, then to sibling cdi-docs)
SOFTWARE_DOCS_PATH = os.path.join(os.path.dirname(_REPO_ROOT), "cdi-docs", "docs", "kb", "software")

SOFTWARE_PATH_MAP = {
    "Open data portal": "opendata",
    "Geoportal": "geo",
    "Indicators catalog": "indicators",
    "Metadata catalog": "metadata",
    "Microdata catalog": "microdata",
    "Scientific data repository": "scientific",
    "Statistical production software": "statistical",
}


@app.command()
def build_docs(rewrite=True):
    """Generates docs stubs"""
    software_data = load_jsonl(os.path.join(DATASETS_DIR, "software.jsonl"))
    for row in software_data:
        category = SOFTWARE_PATH_MAP[row["category"]]
        filename = os.path.join(SOFTWARE_DOCS_PATH, category, row["id"] + ".md")
        if os.path.exists(filename) and rewrite is False:
            logger.info("Already exists %s", row["id"])
        else:
            text = SOFTWARE_MD_TEMPLATE % (row["name"], row["category"], row["website"])
            f = open(filename, "w", encoding="utf8")
            f.write(text)
            f.close()
            logger.info("Wrote %s", row["id"])


@app.command()
def get_countries():
    """Generate countries code list"""
    ids = []
    full_data = load_jsonl(os.path.join(DATASETS_DIR, "full.jsonl"))
    text = "COUNTRIES = { "
    for row in full_data:
        for loc in row["coverage"]:
            id = loc["location"]["country"]["id"]
            name = loc["location"]["country"]["name"]
            if id not in ids:
                ids.append(id)
                text += '"%s" : "%s",\n' % (id, name)
            else:
                continue
    text += "}"
    logger.info(text)


METRICS = {
    "has_owner_name": "Has owner organization name",
    "has_owner_type": "Has owner organization type",
    "has_owner_link": "Has owner organization link",
    "has_catalog_type": "Has catalog type",
    "has_country": "Owner country known",
    "has_coverage": "Coverage known",
    "has_macroregion": "Macroregion information known",
    "has_subregion": "Subregion information known",
    "has_description": "Has description",
    "has_langs": "Has languages",
    "has_tags": "Has tags",
    "has_topics": "Has topics",
    "has_endpoints": "Has endpoints",
    "valid_title": "Title is not empty or temporary",
    "perm_records": "Permanent records",
}


@app.command()
def quality_control(mode="full"):
    """Quality control metrics"""
    from rich.console import Console
    from rich.table import Table

    data = load_dataset_jsonl(f"{mode}.jsonl")
    metrics = {}
    for key in METRICS.keys():
        metrics[key] = [key, METRICS[key], 0, 0, 0]
    total = 0
    for d in data:
        total += 1
        if "coverage" in d.keys() and len(d["coverage"]) > 0:
            metrics["has_coverage"][3] += 1
            if "location" in d["coverage"][0].keys():
                location = d["coverage"][0]["location"]
                if "macroregion" in location.keys():
                    metrics["has_macroregion"][3] += 1
        if "langs" in d.keys() and len(d["langs"]) > 0:
            metrics["has_langs"][3] += 1
        if "tags" in d.keys() and len(d["tags"]) > 0:
            metrics["has_tags"][3] += 1
        if "topics" in d.keys() and len(d["topics"]) > 0:
            metrics["has_topics"][3] += 1
        if "endpoints" in d.keys() and len(d["endpoints"]) > 0:
            metrics["has_endpoints"][3] += 1
        if "status" in d.keys() and d["status"] == "active":
            metrics["perm_records"][3] += 1
        if "catalog_type" in d.keys() and d["catalog_type"] not in [None, "Unknown"]:
            metrics["has_catalog_type"][3] += 1
        if (
            "description" in d.keys()
            and d["description"]
            != "This is a temporary record with some data collected but it should be updated befor adding to the index"
        ):
            metrics["has_description"][3] += 1
        if "name" in d.keys():
            if not d["name"].lower() == urlparse(d["link"]).netloc.lower():
                metrics["valid_title"][3] += 1
        if "owner" in d.keys():
            if "type" in d["owner"].keys() and d["owner"]["type"] != "Unknown":
                metrics["has_owner_type"][3] += 1
            if (
                "link" in d["owner"].keys()
                and d["owner"]["link"] is not None
                and len(d["owner"]["link"]) > 0
            ):
                metrics["has_owner_link"][3] += 1
            if (
                "name" in d["owner"].keys()
                and d["owner"]["name"] is not None
                and len(d["owner"]["name"]) > 0
                and d["owner"]["name"] != "Unknown"
            ):
                metrics["has_owner_name"][3] += 1
            if (
                "location" in d["owner"].keys()
                and d["owner"]["location"] is not None
                and "country" in d["owner"]["location"].keys()
                and d["owner"]["location"]["country"]["id"] != "Unknown"
            ):
                metrics["has_country"][3] += 1
            if d["owner"]["type"] in [
                "Regional government",
                "Local government",
                "Unknown",
            ]:
                metrics["has_subregion"][2] += 1
                if (
                    "location" in d["owner"].keys()
                    and d["owner"]["location"] is not None
                    and "subregion" in d["owner"]["location"].keys()
                ):
                    metrics["has_subregion"][3] += 1

        for key in [
            "has_tags",
            "has_langs",
            "has_topics",
            "has_endpoints",
            "has_description",
            "perm_records",
            "has_owner_link",
            "has_owner_type",
            "has_owner_name",
            "valid_title",
            "has_country",
            "has_catalog_type",
            "has_coverage",
            "has_macroregion",
        ]:
            metrics[key][2] += 1
    #    for metric in metrics.values():
    #        print('%s, total %d, found %d, share %0.2f' % (metric[1], metric[2], metric[3], metric[3]*100.0 / metric[2] if metric[2] > 0 else 0))
    table = Table(title="Common Data Index registry. Metadata quality metrics")
    table.add_column("Metric name", justify="right", style="cyan", no_wrap=True)
    table.add_column("Total", style="magenta")
    table.add_column("Count", style="magenta")
    table.add_column("Share", justify="right", style="green", no_wrap=True)
    for metric in metrics.values():
        item = []
        for o in metric[1:-1]:
            item.append(str(o))
        item.append("%0.2f" % (metric[3] * 100.0 / metric[2] if metric[2] > 0 else 0))
        table.add_row(*item)
    table.add_section()
    table.add_row("Total", str(total))
    console = Console()
    console.print(table)


# Data Quality Analysis Helper Functions

def check_missing_topics(record):
    """Check if topics field is missing or empty"""
    if "topics" not in record or not record["topics"] or len(record["topics"]) == 0:
        return {
            "issue_type": "MISSING_TOPICS",
            "field": "topics",
            "current_value": record.get("topics", []),
            "suggested_action": "Add relevant topics based on catalog_type and description",
        }
    return None


def check_missing_tags(record):
    """Check if tags field is missing or empty"""
    if "tags" not in record or not record["tags"] or len(record["tags"]) == 0:
        return {
            "issue_type": "MISSING_TAGS",
            "field": "tags",
            "current_value": record.get("tags", []),
            "suggested_action": "Extract tags from description and catalog_type",
        }
    return None


def check_missing_description(record):
    """Check for placeholder or empty descriptions"""
    description = record.get("description", "")
    placeholder_text = "This is a temporary record with some data collected but it should be updated befor adding to the index"
    
    if not description or description == placeholder_text or description.strip() == "":
        return {
            "issue_type": "MISSING_DESCRIPTION",
            "field": "description",
            "current_value": description if description else None,
            "suggested_action": "Add meaningful description based on portal content and purpose",
        }
    return None


def check_missing_langs(record):
    """Check if langs field is missing or empty"""
    if "langs" not in record or not record["langs"] or len(record["langs"]) == 0:
        return {
            "issue_type": "MISSING_LANGS",
            "field": "langs",
            "current_value": record.get("langs", []),
            "suggested_action": "Add language codes based on portal content and location",
        }
    return None


def check_missing_endpoints(record):
    """Check if API records have missing endpoints"""
    if record.get("api") is True and (
        "endpoints" not in record
        or not record["endpoints"]
        or len(record["endpoints"]) == 0
    ):
        return {
            "issue_type": "MISSING_ENDPOINTS",
            "field": "endpoints",
            "current_value": record.get("endpoints", []),
            "suggested_action": "Add API endpoints based on software type and portal structure",
        }
    return None


def link_serves_as_api_endpoint(software_id, link):
    """Return True when the catalog link itself is already an API/service URL.

    For platforms like GeoServer and ArcGIS Server, many registry entries point
    `link` at the service root (e.g. .../geoserver, .../arcgis/rest/services,
    .../arcgis/services). MapServer CGI URLs (.../mapserv) are the same.
    In those cases a separate `endpoints` list is redundant for discovery.
    """
    if not software_id or not isinstance(link, str) or not link.strip():
        return False
    try:
        parsed = urlparse(link.strip())
    except Exception:
        return False
    path = (parsed.path or "").lower()
    sid = str(software_id).strip().lower()

    if sid in {"geoserver", "geoserver-2"}:
        return "/geoserver" in path
    if sid in {"arcgisserver", "arcgis-server", "arcgis_rest", "esri"}:
        return (
            "/rest/services" in path
            or "/arcgis/rest" in path
            or "/arcgis/services" in path
            or path.endswith("/mapserver")
            or path.endswith("/featureserver")
            or path.endswith("/imageserver")
        )
    if sid == "mapserver":
        return "mapserv" in path
    if sid == "geocortex":
        return "/rest/sites" in path or "/ess/rest" in path
    return False


def check_software_expected_endpoints(record):
    """Check endpoint presence for software that is expected to provide APIs.

    Enrichment-track finding (MEDIUM). When ``api: true``, ``check_missing_endpoints``
    covers the integrity case at IMPORTANT instead.
    """
    software = record.get("software", {}) or {}
    software_id = software.get("id")
    if not software_id:
        return None

    # Skip inactive/deprecated catalogs; their endpoints may be intentionally unavailable.
    if record.get("status") in {"inactive", "deprecated"}:
        return None

    # Explicit api=true is an integrity concern handled by MISSING_ENDPOINTS.
    if record.get("api") is True:
        return None

    software_map = get_cached_software_map()
    software_meta = software_map.get(software_id) if software_map else None
    if not software_meta:
        return None

    has_api = software_meta.get("has_api")
    requires_endpoints = isinstance(has_api, str) and has_api.strip().lower() == "yes"
    if not requires_endpoints:
        return None

    endpoints = record.get("endpoints", [])
    if isinstance(endpoints, list) and len(endpoints) > 0:
        return None

    # Software with no portable anonymous list API is documented in NO_STANDARD_PROBE.
    try:
        from apidetect_urlmaps import NO_STANDARD_PROBE
    except ImportError:
        NO_STANDARD_PROBE = {}
    if software_id in NO_STANDARD_PROBE:
        return None

    # Link already points at the API/service root for known service platforms.
    if link_serves_as_api_endpoint(software_id, record.get("link")):
        return None

    software_suffix = (software_id or "").upper().replace("-", "_")
    issue_type = (
        f"SOFTWARE_EXPECTED_ENDPOINTS_MISSING_{software_suffix}"
        if software_suffix
        else "SOFTWARE_EXPECTED_ENDPOINTS_MISSING"
    )
    return {
        "issue_type": issue_type,
        "field": "endpoints",
        "current_value": {
            "software_id": software_id,
            "has_api": has_api,
            "endpoints_count": 0,
        },
        "suggested_action": (
            f"Add at least one endpoint because software.id='{software_id}' "
            "is marked as API-capable in software definitions"
        ),
    }


def check_owner_info(record):
    """Check completeness of owner information"""
    issues = []
    owner = record.get("owner", {})
    
    if not owner.get("name") or owner.get("name") == "Unknown" or owner.get("name") == "":
        issues.append({
            "issue_type": "MISSING_OWNER_NAME",
            "field": "owner.name",
            "current_value": owner.get("name"),
            "suggested_action": "Add owner organization name",
        })
    else:
        owner_name = owner.get("name")
        if isinstance(owner_name, str):
            owner_name_norm = owner_name.strip().lower()
            placeholder_owner_names = {
                "unknown",
                "not specified",
                "unspecified",
                "not available",
                "n/a",
                "na",
                "none",
                "null",
                "tbd",
                "to be determined",
                "placeholder",
                "-",
            }
            if owner_name_norm in placeholder_owner_names:
                issues.append({
                    "issue_type": "PLACEHOLDER_OWNER_NAME",
                    "field": "owner.name",
                    "current_value": owner_name,
                    "suggested_action": "Replace placeholder owner name with a real organization name",
                })
    
    if not owner.get("type") or owner.get("type") == "Unknown":
        issues.append({
            "issue_type": "MISSING_OWNER_TYPE",
            "field": "owner.type",
            "current_value": owner.get("type"),
            "suggested_action": "Add owner organization type (e.g., Academy, Government, etc.)",
        })
    
    if not owner.get("link") or owner.get("link") == "":
        issues.append({
            "issue_type": "MISSING_OWNER_LINK",
            "field": "owner.link",
            "current_value": owner.get("link"),
            "suggested_action": "Add owner organization website URL",
        })
    
    owner_location = owner.get("location", {})
    if not owner_location or not owner_location.get("country") or owner_location.get("country", {}).get("id") == "Unknown":
        issues.append({
            "issue_type": "MISSING_OWNER_LOCATION",
            "field": "owner.location",
            "current_value": owner_location,
            "suggested_action": "Add owner organization location with country information",
        })

    owner_type = owner.get("type")
    owner_type_normalized = owner_type.strip().lower() if isinstance(owner_type, str) else None
    if owner_type_normalized in {"regional government", "local government"} and owner_location:
        level_value = owner_location.get("level")
        try:
            level_is_30 = int(level_value) == 30
        except (TypeError, ValueError):
            level_is_30 = False

        subregion = owner_location.get("subregion")
        has_subregion = isinstance(subregion, dict) and bool(subregion.get("id")) and bool(subregion.get("name"))

        if not level_is_30 or not has_subregion:
            issues.append({
                "issue_type": "OWNER_LOCATION_SUBREGION_REQUIRED",
                "field": "owner.location",
                "current_value": owner_location,
                "suggested_action": (
                    "For Regional government and Local government owners, set owner.location.level "
                    "to 30 and include owner.location.subregion with id and name."
                ),
            })

    # Verify that if record has owner subregion, the file is in the correct subregion directory (not Federal)
    subregion = owner_location.get("subregion") if owner_location else None
    has_owner_subregion = (
        isinstance(subregion, dict)
        and isinstance(subregion.get("id"), str)
        and bool(subregion.get("id", "").strip())
    )
    if has_owner_subregion:
        file_path = record.get("_file_path", "")
        if isinstance(file_path, str) and file_path:
            path_parts = file_path.split(os.sep)
            # Expected: {country}/{admin_dir}/{catalog_type}/{id}.yaml
            if len(path_parts) >= 4:
                admin_dir = path_parts[1]
                subregion_id = subregion.get("id", "").strip()
                if admin_dir == "Federal" and subregion_id:
                    # For EU/Federal files, destination must use owner country from subregion (e.g. FR-GES -> FR)
                    country_from_path = path_parts[0] if path_parts else ""
                    catalog_type = path_parts[2] if len(path_parts) > 2 else ""
                    if country_from_path == "EU" and "-" in subregion_id:
                        dst_country = subregion_id.split("-")[0]
                        dst_path = f"{dst_country}/{subregion_id}/{catalog_type}/"
                        suggested_action = (
                            f"Move this record from EU/Federal/ to {dst_path} under data/entities "
                            f"(owner country {dst_country}), or remove owner.location.subregion if the record is truly federal."
                        )
                    else:
                        suggested_action = (
                            f"Move this record from 'Federal' to the '{subregion_id}' subregion directory "
                            "under data/entities, or remove owner.location.subregion if the record is truly federal."
                        )
                    issues.append({
                        "issue_type": "OWNER_SUBREGION_FEDERAL_DIRECTORY_MISMATCH",
                        "field": "owner.location.subregion",
                        "current_value": {
                            "owner_subregion_id": subregion_id,
                            "file_admin_dir": admin_dir,
                            "file_path": file_path,
                        },
                        "suggested_action": suggested_action,
                    })

    # Verify that if record file is in a subregion directory, owner.location.subregion must match that directory
    file_path = record.get("_file_path", "")
    if isinstance(file_path, str) and file_path:
        path_parts = file_path.split(os.sep)
        # Expected: {country}/{admin_dir}/{catalog_type}/{id}.yaml
        if len(path_parts) >= 4:
            admin_dir = path_parts[1]
            country_from_path = path_parts[0] if path_parts else ""
            # Subregion dirs are typically {country}-{subdivision} e.g. US-TX, US-CA, ID-JB
            is_subregion_dir = (
                admin_dir != "Federal"
                and "-" in admin_dir
                and admin_dir.startswith(f"{country_from_path}-")
            )
            if is_subregion_dir:
                subregion = owner_location.get("subregion") if owner_location else None
                owner_subregion_id = (
                    subregion.get("id", "").strip()
                    if isinstance(subregion, dict) and subregion.get("id")
                    else None
                )
                if owner_subregion_id != admin_dir:
                    issues.append({
                        "issue_type": "OWNER_LOCATION_SUBREGION_REQUIRED",
                        "field": "owner.location.subregion",
                        "current_value": {
                            "file_admin_dir": admin_dir,
                            "owner_subregion_id": owner_subregion_id,
                            "file_path": file_path,
                        },
                        "suggested_action": (
                            f"Record is in subregion directory '{admin_dir}' but owner.location.subregion "
                            f"is missing or mismatched (current: {owner_subregion_id!r}). "
                            f"Add owner.location.subregion with id='{admin_dir}' and name, or move the file to Federal."
                        ),
                    })

    return issues if issues else None


def check_coverage(record):
    """Check if coverage field is missing or empty"""
    if "coverage" not in record or not record["coverage"] or len(record["coverage"]) == 0:
        return {
            "issue_type": "MISSING_COVERAGE",
            "field": "coverage",
            "current_value": record.get("coverage", []),
            "suggested_action": "Add coverage information with location details",
        }
    return None


def check_placeholder_values(record):
    """Check for placeholder values like 'Unknown', 'None', etc."""
    issues = []
    
    # Check catalog_type
    catalog_type = record.get("catalog_type")
    if catalog_type in [None, "Unknown", ""]:
        issues.append({
            "issue_type": "PLACEHOLDER_CATALOG_TYPE",
            "field": "catalog_type",
            "current_value": catalog_type,
            "suggested_action": "Set appropriate catalog_type based on portal content",
        })
    
    # Check status
    status = record.get("status")
    if status in [None, "Unknown", ""]:
        issues.append({
            "issue_type": "PLACEHOLDER_STATUS",
            "field": "status",
            "current_value": status,
            "suggested_action": "Set status to 'active', 'inactive', 'uncertain', 'scheduled', or 'deprecated'",
        })
    
    # Check software
    software = record.get("software", {})
    if not software or software.get("id") in [None, "Unknown", ""] or software.get("name") in [None, "Unknown", ""]:
        issues.append({
            "issue_type": "PLACEHOLDER_SOFTWARE",
            "field": "software",
            "current_value": software,
            "suggested_action": "Set software.id and software.name based on portal platform",
        })
    
    return issues if issues else None


def check_urls(record):
    """Validate URL formats"""
    issues = []
    
    # Check main link
    link = record.get("link")
    if link:
        issue = _validate_url_format(link, "link", "INVALID_URL")
        if issue:
            issues.append(issue)
    
    # Check owner link
    owner_link = record.get("owner", {}).get("link")
    if owner_link:
        issue = _validate_url_format(owner_link, "owner.link", "INVALID_OWNER_URL")
        if issue:
            issues.append(issue)
    
    # Check endpoint URLs
    endpoints = record.get("endpoints", [])
    for idx, endpoint in enumerate(endpoints):
        endpoint_url = endpoint.get("url")
        if endpoint_url:
            issue = _validate_url_format(
                endpoint_url,
                f"endpoints[{idx}].url",
                "INVALID_ENDPOINT_URL",
            )
            if issue:
                issues.append(issue)

    catalog_export = record.get("catalog_export")
    if catalog_export:
        issue = _validate_url_format(
            catalog_export,
            "catalog_export",
            "INVALID_CATALOG_EXPORT_URL",
        )
        if issue:
            issues.append(issue)

    return issues if issues else None


def check_required_fields(record):
    """Check for missing required fields based on schema"""
    issues = []
    required_fields = ["id", "uid", "name", "link", "catalog_type", "status", "software", "owner"]
    
    for field in required_fields:
        if field not in record or record[field] is None:
            issues.append({
                "issue_type": "MISSING_REQUIRED_FIELD",
                "field": field,
                "current_value": None,
                "suggested_action": f"Add required field: {field}",
            })
        elif field == "software" and (not isinstance(record[field], dict) or not record[field].get("id")):
            issues.append({
                "issue_type": "MISSING_REQUIRED_FIELD",
                "field": "software.id",
                "current_value": record.get("software"),
                "suggested_action": "Add required field: software.id",
            })
        elif field == "owner" and (not isinstance(record[field], dict) or not record[field].get("name")):
            issues.append({
                "issue_type": "MISSING_REQUIRED_FIELD",
                "field": "owner.name",
                "current_value": record.get("owner"),
                "suggested_action": "Add required field: owner.name",
            })
    
    return issues if issues else None


def check_identifiers(record):
    """Check for missing or incomplete identifiers"""
    issues = []
    
    identifiers = record.get("identifiers", [])
    if identifiers and len(identifiers) > 0:
        for idx, identifier in enumerate(identifiers):
            if not identifier.get("id") or not identifier.get("value"):
                issues.append({
                    "issue_type": "INCOMPLETE_IDENTIFIER",
                    "field": f"identifiers[{idx}]",
                    "current_value": identifier,
                    "suggested_action": "Add id and value fields to identifier",
                })
    
    return issues if issues else None


def check_license_completeness(record):
    """Check license information completeness"""
    issues = []
    rights = record.get("rights", {})
    
    license_id = rights.get("license_id")
    license_name = rights.get("license_name")
    license_url = rights.get("license_url")
    
    # Check for inconsistent combinations
    if license_name and not license_url:
        issues.append({
            "issue_type": "INCONSISTENT_LICENSE",
            "field": "rights.license_url",
            "current_value": {"license_name": license_name, "license_url": license_url},
            "suggested_action": "Add license_url to complement license_name",
        })
    elif license_id and not (license_name or license_url):
        issues.append({
            "issue_type": "INCONSISTENT_LICENSE",
            "field": "rights.license_name or rights.license_url",
            "current_value": {"license_id": license_id},
            "suggested_action": "Add license_name or license_url to complement license_id",
        })
    
    return issues if issues else None


def check_api_status_coherence(record):
    """Check API status coherence"""
    issues = []
    
    api = record.get("api", False)
    api_status = record.get("api_status")
    endpoints = record.get("endpoints", [])
    
    # Check if api_status is missing
    if api_status is None or api_status == "":
        issues.append({
            "issue_type": "MISSING_API_STATUS",
            "field": "api_status",
            "current_value": api_status,
            "suggested_action": "Set api_status to 'active', 'inactive', or 'uncertain'",
        })
    
    # Check for mismatches. A retired catalog may keep endpoints with
    # api_status inactive; that state is required by STATUS_API_STATUS_MISMATCH.
    status = record.get("status")
    retired = status in {"inactive", "deprecated"}
    if api is True:
        if api_status in ["inactive", "uncertain"] and len(endpoints) > 0:
            if not (retired and api_status == "inactive"):
                issues.append({
                    "issue_type": "API_STATUS_MISMATCH",
                    "field": "api_status",
                    "current_value": f"api={api}, api_status={api_status}, endpoints={len(endpoints)}",
                    "suggested_action": f"Update api_status to 'active' since endpoints are present",
                })
    elif api is False and len(endpoints) > 0:
        issues.append({
            "issue_type": "API_STATUS_MISMATCH",
            "field": "api",
            "current_value": f"api={api}, endpoints={len(endpoints)}",
            "suggested_action": "Set api=True since endpoints are present, or remove endpoints",
        })
    
    return issues if issues else None


def check_content_types_access_mode(record):
    """Check for missing content_types or access_mode"""
    issues = []
    
    content_types = record.get("content_types", [])
    if not content_types or len(content_types) == 0:
        issues.append({
            "issue_type": "MISSING_CONTENT_TYPES",
            "field": "content_types",
            "current_value": content_types,
            "suggested_action": "Add content_types (e.g., ['dataset', 'map_layer'])",
        })
    
    access_mode = record.get("access_mode", [])
    if not access_mode or len(access_mode) == 0:
        issues.append({
            "issue_type": "MISSING_ACCESS_MODE",
            "field": "access_mode",
            "current_value": access_mode,
            "suggested_action": "Add access_mode (e.g., ['open'])",
        })
    
    return issues if issues else None


def check_language_validation(record):
    """Check language codes validity"""
    issues = []
    langs = record.get("langs", [])
    
    for idx, lang in enumerate(langs):
        if not is_valid_language(lang):
            issues.append({
                "issue_type": "INVALID_LANGUAGE",
                "field": f"langs[{idx}]",
                "current_value": lang,
                "suggested_action": "Ensure language has both 'id' and 'name' fields",
            })
    
    return issues if issues else None


def check_coverage_normalization(record):
    """Check coverage normalization issues"""
    issues = []
    coverage = record.get("coverage", [])
    
    # Track seen country+level+subregion combinations for duplicates.
    # Distinct subregions at the same country and level (e.g. US-NJ and US-NY)
    # are legitimate multi-jurisdiction coverage, not duplicates.
    seen_combinations = set()
    
    for idx, cov_entry in enumerate(coverage):
        location = cov_entry.get("location", {})
        country = location.get("country", {})
        country_id = country.get("id")
        
        if country_id:
            # Check for missing level
            if "level" not in location or location.get("level") is None:
                issues.append({
                    "issue_type": "COVERAGE_NORMALIZATION",
                    "field": f"coverage[{idx}].location.level",
                    "current_value": location,
                    "suggested_action": "Add level field to coverage location",
                })
            
            # Check for missing macroregion when country is present
            if "macroregion" not in location or not location.get("macroregion"):
                issues.append({
                    "issue_type": "COVERAGE_NORMALIZATION",
                    "field": f"coverage[{idx}].location.macroregion",
                    "current_value": location,
                    "suggested_action": "Add macroregion information to coverage location",
                })
            
            # Check for duplicates of the same location, not extra subregions
            level = location.get("level")
            subregion_id = (location.get("subregion") or {}).get("id")
            combo = (country_id, level, subregion_id)
            if combo in seen_combinations:
                issues.append({
                    "issue_type": "DUPLICATE_COVERAGE",
                    "field": f"coverage[{idx}]",
                    "current_value": cov_entry,
                    "suggested_action": "Remove duplicate coverage entry",
                })
            seen_combinations.add(combo)
    
    return issues if issues else None


def check_software_normalization(record):
    """Check software ID and name normalization"""
    issues = []
    software = record.get("software", {})
    
    if not software:
        return None
    
    software_id = software.get("id")
    software_name = software.get("name")
    
    if not software_id:
        return None
    
    software_map = get_cached_software_map()
    
    # Check if software ID exists in known software
    if software_map and software_id not in software_map:
        issues.append({
            "issue_type": "SOFTWARE_ID_UNKNOWN",
            "field": "software.id",
            "current_value": software_id,
            "suggested_action": f"Verify software.id '{software_id}' exists in software definitions",
        })
    elif software_map and software_id in software_map:
        # Check if name matches
        expected_name = software_map[software_id].get("name", "")
        if expected_name and software_name and software_name != expected_name:
            issues.append({
                "issue_type": "SOFTWARE_NAME_MISMATCH",
                "field": "software.name",
                "current_value": f"id={software_id}, name={software_name}",
                "suggested_action": f"Update software.name to '{expected_name}' to match software.id",
            })
    
    return issues if issues else None


def check_catalog_software_coherence(record):
    """Check if catalog_type matches expected type for software"""
    issues = []
    
    software = record.get("software", {})
    software_id = software.get("id")
    catalog_type = record.get("catalog_type")
    
    if not software_id or not catalog_type:
        return None

    allowed = MAP_SOFTWARE_ALLOWED_CATALOG_TYPES.get(software_id)
    if allowed is not None:
        if catalog_type not in allowed:
            allowed_str = ", ".join(f"'{t}'" for t in sorted(allowed))
            issues.append({
                "issue_type": "CATALOG_SOFTWARE_MISMATCH",
                "field": "catalog_type",
                "current_value": f"catalog_type={catalog_type}, software.id={software_id}",
                "suggested_action": (
                    f"Update catalog_type to one of: {allowed_str} to match software.id"
                ),
            })
    elif software_id in MAP_SOFTWARE_OWNER_CATALOG_TYPE:
        expected_type = MAP_SOFTWARE_OWNER_CATALOG_TYPE[software_id]
        if catalog_type != expected_type:
            issues.append({
                "issue_type": "CATALOG_SOFTWARE_MISMATCH",
                "field": "catalog_type",
                "current_value": f"catalog_type={catalog_type}, software.id={software_id}",
                "suggested_action": f"Update catalog_type to '{expected_type}' to match software.id",
            })
    
    return issues if issues else None


def _iter_software_yaml_files() -> List[str]:
    """Return software YAML files excluding dictionaries/templates."""
    files = []
    for root, _, filenames in os.walk(SOFTWARE_DIR):
        for filename in filenames:
            if not filename.endswith(".yaml"):
                continue
            if filename in {"types.yaml", "_template.tmpl"}:
                continue
            files.append(os.path.join(root, filename))
    return files


def _load_software_definitions() -> Dict[str, Dict[str, Any]]:
    """Load software records keyed by software id."""
    software_defs: Dict[str, Dict[str, Any]] = {}
    for filename in _iter_software_yaml_files():
        try:
            with open(filename, "r", encoding="utf8") as f:
                record = yaml.load(f, Loader=Loader)
            if record and record.get("id"):
                software_defs[record["id"]] = record
        except Exception as e:
            logger.warning("Failed to read software record %s: %s", filename, e)
    return software_defs


# Version is commonly published for installable OSS platforms, not SaaS viewers.
SOFTWARE_COVERAGE_VERSION_SUBTYPES = frozenset(
    {
        "data_portal_platform",
        "scientific_repository_platform",
        "geospatial_service_middleware",
        "protocol_or_api_server",
        "metadata_registry_platform",
        "microdata_catalog_platform",
    }
)
# Public VCS URLs are expected for the same OSS group plus domain/indicator stacks.
SOFTWARE_COVERAGE_REPO_SUBTYPES = SOFTWARE_COVERAGE_VERSION_SUBTYPES | frozenset(
    {
        "domain_data_infrastructure",
        "indicators_data_platform",
    }
)
SOFTWARE_COVERAGE_GLOBAL_FIELDS = ("license", "documentation_url")


def _software_field_present(record: Dict[str, Any], field: str) -> bool:
    """Return True when a coverage field has a non-empty value."""
    value = record.get(field)
    return value not in (None, "", [], {})


def _software_counts_toward_coverage(record: Dict[str, Any], field: str) -> bool:
    """Return True when this record is in the coverage denominator for field."""
    if field in SOFTWARE_COVERAGE_GLOBAL_FIELDS:
        return True
    subtype = record.get("subtype")
    if field == "version":
        return subtype in SOFTWARE_COVERAGE_VERSION_SUBTYPES
    if field == "repository_url":
        return subtype in SOFTWARE_COVERAGE_REPO_SUBTYPES
    return True


def _collect_catalog_software_ids() -> Counter:
    """Collect software.id usage from entities and scheduled YAML files."""
    usage = Counter()
    roots = [ROOT_DIR, SCHEDULED_DIR]
    for base in roots:
        if not os.path.exists(base):
            continue
        for root, _, filenames in os.walk(base):
            for filename in filenames:
                if not filename.endswith(".yaml"):
                    continue
                filepath = os.path.join(root, filename)
                try:
                    with open(filepath, "r", encoding="utf8") as f:
                        record = yaml.load(f, Loader=Loader)
                    if not record:
                        continue
                    software_id = (record.get("software") or {}).get("id")
                    if software_id:
                        usage[software_id] += 1
                except Exception as e:
                    logger.warning("Failed to parse catalog file %s: %s", filepath, e)
    return usage


@app.command("validate-software")
def validate_software(
    min_license_coverage: float = typer.Option(
        0.10,
        "--min-license-coverage",
        help="Minimum license coverage ratio (0..1)",
    ),
    min_version_coverage: float = typer.Option(
        0.25,
        "--min-version-coverage",
        help="Minimum version coverage ratio (0..1)",
    ),
    min_docs_coverage: float = typer.Option(
        0.65,
        "--min-docs-coverage",
        help="Minimum documentation_url coverage ratio (0..1)",
    ),
    min_repo_coverage: float = typer.Option(
        0.55,
        "--min-repo-coverage",
        help="Minimum repository_url coverage ratio (0..1)",
    ),
):
    """
    Validate software registry quality gates.

    Gates:
    - schema validity against data/schemes/software.json
    - profile checks from validate_software_profile()
    - software_ids.yaml matches data/software YAML (run sync-software-maps)
    - unresolved software IDs in catalogs
    - minimum coverage thresholds for key fields (version and
      repository_url are scoped to OSS subtypes, not SaaS viewers)
    """
    from cerberus import Validator

    schema_file = os.path.join(_REPO_ROOT, "data", "schemes", "software.json")
    with open(schema_file, "r", encoding="utf8") as f:
        schema = json.load(f)
    validator = Validator(schema)

    files = _iter_software_yaml_files()
    total = 0
    present = {"license": 0, "version": 0, "documentation_url": 0, "repository_url": 0}
    eligible = {"license": 0, "version": 0, "documentation_url": 0, "repository_url": 0}
    schema_errors = []
    profile_issues = []
    software_defs = {}

    for filepath in files:
        total += 1
        with open(filepath, "r", encoding="utf8") as f:
            record = yaml.load(f, Loader=Loader)
        rel_path = os.path.relpath(filepath, _REPO_ROOT)

        if not record or not record.get("id"):
            schema_errors.append((rel_path, "Missing or invalid software record/id"))
            continue

        software_defs[record["id"]] = record

        if not validator.validate(record, schema):
            schema_errors.append((rel_path, dict(validator.errors)))

        for issue in validate_software_profile(record):
            issue["file_path"] = rel_path
            profile_issues.append(issue)

        parent = os.path.basename(os.path.dirname(filepath))
        expected_folder = MAP_CATALOG_TYPE_SUBDIR.get(record.get("category"))
        if (
            parent != os.path.basename(SOFTWARE_DIR)
            and expected_folder
            and parent != expected_folder
        ):
            profile_issues.append(
                {
                    "file_path": rel_path,
                    "issue_type": "SOFTWARE_FOLDER_CATEGORY_MISMATCH",
                    "field": "category",
                    "current_value": f"folder={parent}, category={record.get('category')}",
                    "suggested_action": (
                        f"Move the file to data/software/{expected_folder}/ "
                        "or align category with the folder"
                    ),
                }
            )

        for field in present.keys():
            if not _software_counts_toward_coverage(record, field):
                continue
            eligible[field] += 1
            if _software_field_present(record, field):
                present[field] += 1

    # Resolve IDs referenced in software_ids.yaml
    with open(SOFTWARE_IDS_PATH, "r", encoding="utf8") as f:
        software_ids_text = f.read()
    software_ids_ref = set(yaml.safe_load(software_ids_text) or [])
    defined_ids = set(software_defs.keys())
    expected_ids_text = render_software_ids_yaml(sorted(defined_ids))
    ids_file_stale = software_ids_text != expected_ids_text
    ref_missing_defs = sorted(software_ids_ref - defined_ids)
    defs_missing_ref = sorted(defined_ids - software_ids_ref)

    # Resolve IDs used in catalogs
    catalog_usage = _collect_catalog_software_ids()
    used_ids = set(catalog_usage.keys())
    used_missing_defs = sorted(used_ids - defined_ids)

    coverage = {
        k: (present[k] / eligible[k] if eligible[k] else 1.0) for k in present.keys()
    }
    threshold_failures = []
    thresholds = {
        "license": min_license_coverage,
        "version": min_version_coverage,
        "documentation_url": min_docs_coverage,
        "repository_url": min_repo_coverage,
    }
    for field, minimum in thresholds.items():
        if coverage[field] < minimum:
            threshold_failures.append(
                (field, coverage[field], minimum, eligible[field])
            )

    typer.echo("Software validation report")
    typer.echo(f"  Total software records: {total}")
    typer.echo(
        "  Coverage: "
        f"license={coverage['license']:.1%} ({eligible['license']}), "
        f"version={coverage['version']:.1%} ({eligible['version']} OSS), "
        f"documentation_url={coverage['documentation_url']:.1%} ({eligible['documentation_url']}), "
        f"repository_url={coverage['repository_url']:.1%} ({eligible['repository_url']} OSS)"
    )
    typer.echo(f"  Schema errors: {len(schema_errors)}")
    typer.echo(f"  Profile issues: {len(profile_issues)}")
    typer.echo(f"  Reference IDs missing definitions: {len(ref_missing_defs)}")
    typer.echo(f"  Definitions missing from software_ids.yaml: {len(defs_missing_ref)}")
    typer.echo(f"  software_ids.yaml stale: {ids_file_stale}")
    typer.echo(f"  Catalog IDs missing definitions: {len(used_missing_defs)}")
    typer.echo(f"  Threshold failures: {len(threshold_failures)}")

    if schema_errors:
        typer.echo("\nSchema errors (first 10):")
        for rel_path, err in schema_errors[:10]:
            typer.echo(f"  - {rel_path}: {err}")
    if profile_issues:
        typer.echo("\nProfile issues (first 10):")
        for issue in profile_issues[:10]:
            typer.echo(
                f"  - {issue.get('file_path')}: "
                f"{issue.get('issue_type')} ({issue.get('field')})"
            )
    if ref_missing_defs:
        typer.echo("\nReference IDs with no software definition:")
        for software_id in ref_missing_defs[:20]:
            typer.echo(f"  - {software_id}")
    if defs_missing_ref:
        typer.echo("\nSoftware YAML IDs missing from software_ids.yaml:")
        for software_id in defs_missing_ref[:20]:
            typer.echo(f"  - {software_id}")
    if ids_file_stale:
        typer.echo(
            "\nsoftware_ids.yaml is stale. Run: "
            "python scripts/builder.py sync-software-maps"
        )
    if used_missing_defs:
        typer.echo("\nCatalog software IDs with no software definition:")
        for software_id in used_missing_defs[:20]:
            count = catalog_usage.get(software_id, 0)
            typer.echo(f"  - {software_id} (used by {count} record(s))")
    if threshold_failures:
        typer.echo("\nCoverage threshold failures:")
        for field, value, minimum, population in threshold_failures:
            typer.echo(
                f"  - {field}: {value:.1%} < {minimum:.1%} "
                f"(n={population})"
            )

    has_failures = any(
        [
            schema_errors,
            profile_issues,
            ref_missing_defs,
            defs_missing_ref,
            ids_file_stale,
            used_missing_defs,
            threshold_failures,
        ]
    )
    if has_failures:
        raise typer.Exit(1)
    typer.echo("\nAll software quality gates passed.")


@app.command("sync-software-maps")
def sync_software_maps():
    """Rewrite data/reference/software_ids.yaml from data/software YAML."""
    text = render_software_ids_yaml()
    with open(SOFTWARE_IDS_PATH, "w", encoding="utf8") as handle:
        handle.write(text)
    id_count = sum(1 for line in text.splitlines() if line.startswith("- "))
    typer.echo(f"Wrote {SOFTWARE_IDS_PATH} ({id_count} ids)")


def validate_software_profile(software_record):
    """Validate extended software profile fields"""
    issues = []
    allowed_subtypes = {
        "data_portal_platform",
        "scientific_repository_platform",
        "geospatial_catalog_platform",
        "microdata_catalog_platform",
        "indicators_data_platform",
        "metadata_registry_platform",
        "protocol_or_api_server",
        "geospatial_service_middleware",
        "cms_or_app_framework",
        "managed_saas_service",
        "domain_data_infrastructure",
        "general_software",
        "statistical_processing_system",
        "confidential_analysis_system",
    }
    allowed_subtypes_by_category = {
        "Open data portal": {
            "data_portal_platform",
            "cms_or_app_framework",
            "managed_saas_service",
            "protocol_or_api_server",
            "general_software",
        },
        "Geoportal": {
            "geospatial_catalog_platform",
            "geospatial_service_middleware",
            "protocol_or_api_server",
            "managed_saas_service",
            "domain_data_infrastructure",
            "general_software",
        },
        "Scientific data repository": {
            "scientific_repository_platform",
            "managed_saas_service",
            "domain_data_infrastructure",
            "protocol_or_api_server",
            "general_software",
        },
        "Microdata catalog": {
            "microdata_catalog_platform",
            "managed_saas_service",
            "general_software",
        },
        "Indicators catalog": {
            "indicators_data_platform",
            "managed_saas_service",
            "protocol_or_api_server",
            "cms_or_app_framework",
            "general_software",
        },
        "Metadata catalog": {
            "metadata_registry_platform",
            "protocol_or_api_server",
            "general_software",
        },
        "Statistical production software": {
            "statistical_processing_system",
            "confidential_analysis_system",
        },
    }
    
    if not software_record or software_record.get("type") != "Software":
        return issues
    
    software_id = software_record.get("id", "unknown")
    subtype = software_record.get("subtype")
    category = software_record.get("category")

    if not subtype:
        issues.append({
            "issue_type": "SOFTWARE_SUBTYPE_MISSING",
            "field": "subtype",
            "current_value": subtype,
            "suggested_action": "Add subtype using controlled taxonomy values",
        })
    elif subtype not in allowed_subtypes:
        issues.append({
            "issue_type": "SOFTWARE_SUBTYPE_INVALID",
            "field": "subtype",
            "current_value": subtype,
            "suggested_action": "Use a supported subtype value from software schema",
        })
    elif category in allowed_subtypes_by_category and subtype not in allowed_subtypes_by_category[category]:
        issues.append({
            "issue_type": "SOFTWARE_SUBTYPE_CATEGORY_MISMATCH",
            "field": "subtype",
            "current_value": f"category={category}, subtype={subtype}",
            "suggested_action": "Align subtype with category-specific subtype taxonomy",
        })
    
    # Validate version format
    version = software_record.get("version")
    if version and version not in [None, "latest", "unknown"]:
        # Version should be semantic versioning or date format
        version_pattern = re.compile(r'^(\d+\.\d+\.\d+|v?\d+\.\d+|latest|\d{4}-\d{2}-\d{2})$')
        if not version_pattern.match(str(version)):
            issues.append({
                "issue_type": "SOFTWARE_VERSION_FORMAT",
                "field": "version",
                "current_value": version,
                "suggested_action": "Version should follow semantic versioning (e.g., 2.10.0) or date format (YYYY-MM-DD)",
            })
    
    # Validate URLs
    url_fields = ["repository_url", "documentation_url", "changelog_url"]
    for field in url_fields:
        url = software_record.get(field)
        if url:
            try:
                parsed = urlparse(url)
                if not parsed.scheme or not parsed.netloc:
                    issues.append({
                        "issue_type": "SOFTWARE_INVALID_URL",
                        "field": field,
                        "current_value": url,
                        "suggested_action": f"URL should be a valid HTTP/HTTPS URL",
                    })
            except Exception:
                issues.append({
                    "issue_type": "SOFTWARE_INVALID_URL",
                    "field": field,
                    "current_value": url,
                    "suggested_action": f"URL format is invalid",
                })
    
    # Validate release_date format
    release_date = software_record.get("release_date")
    if release_date:
        date_pattern = re.compile(r'^\d{4}-\d{2}-\d{2}$')
        if not date_pattern.match(str(release_date)):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_DATE",
                "field": "release_date",
                "current_value": release_date,
                "suggested_action": "Release date should be in ISO format (YYYY-MM-DD)",
            })
    
    # Validate last_updated format
    last_updated = software_record.get("last_updated")
    if last_updated:
        datetime_pattern = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$')
        if not datetime_pattern.match(str(last_updated)):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_DATETIME",
                "field": "last_updated",
                "current_value": last_updated,
                "suggested_action": "Last updated should be in ISO 8601 format (YYYY-MM-DDTHH:MM:SSZ)",
            })
    
    # Validate plugins structure
    plugins = software_record.get("plugins")
    if plugins is not None:
        if not isinstance(plugins, list):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_PLUGINS",
                "field": "plugins",
                "current_value": type(plugins).__name__,
                "suggested_action": "Plugins should be a list of objects with 'name' field",
            })
        else:
            for idx, plugin in enumerate(plugins):
                if not isinstance(plugin, dict):
                    issues.append({
                        "issue_type": "SOFTWARE_INVALID_PLUGIN_ITEM",
                        "field": f"plugins[{idx}]",
                        "current_value": type(plugin).__name__,
                        "suggested_action": "Each plugin should be an object with 'name' field",
                    })
                elif "name" not in plugin:
                    issues.append({
                        "issue_type": "SOFTWARE_PLUGIN_MISSING_NAME",
                        "field": f"plugins[{idx}]",
                        "current_value": plugin,
                        "suggested_action": "Plugin object must have 'name' field",
                    })
    
    # Validate capabilities structure
    capabilities = software_record.get("capabilities")
    if capabilities is not None:
        if not isinstance(capabilities, list):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_CAPABILITIES",
                "field": "capabilities",
                "current_value": type(capabilities).__name__,
                "suggested_action": "Capabilities should be a list of strings",
            })
        else:
            for idx, capability in enumerate(capabilities):
                if not isinstance(capability, str):
                    issues.append({
                        "issue_type": "SOFTWARE_INVALID_CAPABILITY_ITEM",
                        "field": f"capabilities[{idx}]",
                        "current_value": type(capability).__name__,
                        "suggested_action": "Each capability should be a string",
                    })
    
    # Validate export_formats structure
    export_formats = software_record.get("export_formats")
    if export_formats is not None:
        if not isinstance(export_formats, list):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_EXPORT_FORMATS",
                "field": "export_formats",
                "current_value": type(export_formats).__name__,
                "suggested_action": "Export formats should be a list of strings",
            })
        else:
            for idx, fmt in enumerate(export_formats):
                if not isinstance(fmt, str):
                    issues.append({
                        "issue_type": "SOFTWARE_INVALID_EXPORT_FORMAT_ITEM",
                        "field": f"export_formats[{idx}]",
                        "current_value": type(fmt).__name__,
                        "suggested_action": "Each export format should be a string",
                    })
    
    # Validate license structure
    license_obj = software_record.get("license")
    if license_obj is not None:
        if not isinstance(license_obj, dict):
            issues.append({
                "issue_type": "SOFTWARE_INVALID_LICENSE",
                "field": "license",
                "current_value": type(license_obj).__name__,
                "suggested_action": "License should be an object with 'type' field",
            })
        elif "type" not in license_obj:
            issues.append({
                "issue_type": "SOFTWARE_LICENSE_MISSING_TYPE",
                "field": "license",
                "current_value": license_obj,
                "suggested_action": "License object must have 'type' field",
            })
    
    return issues


def check_tag_topic_hygiene(record):
    """Check tag and topic hygiene"""
    issues = []
    
    # Check tags
    tags = record.get("tags", [])
    seen_tags = set()
    for idx, tag in enumerate(tags):
        if not isinstance(tag, str):
            continue
        
        tag_lower = tag.lower().strip()
        
        # Check for very short or long tags
        if len(tag_lower) < 3:
            issues.append({
                "issue_type": "TAG_HYGIENE",
                "field": f"tags[{idx}]",
                "current_value": tag,
                "suggested_action": "Tag is too short (less than 3 characters), consider removing or expanding",
            })
        elif len(tag_lower) > 40:
            issues.append({
                "issue_type": "TAG_HYGIENE",
                "field": f"tags[{idx}]",
                "current_value": tag,
                "suggested_action": "Tag is too long (more than 40 characters), consider shortening",
            })
        
        # Check for duplicates (case-insensitive)
        if tag_lower in seen_tags:
            issues.append({
                "issue_type": "DUPLICATE_TAGS",
                "field": f"tags[{idx}]",
                "current_value": tag,
                "suggested_action": "Remove duplicate tag",
            })
        seen_tags.add(tag_lower)
    
    # Check topics
    topics = record.get("topics", [])
    for idx, topic in enumerate(topics):
        if not isinstance(topic, dict):
            # Schema expects {type, id, name} dicts; bare strings are a violation
            issues.append({
                "issue_type": "TOPIC_SCHEMA_VIOLATION",
                "field": f"topics[{idx}]",
                "current_value": topic,
                "suggested_action": (
                    "Topics should be objects with type, id, and/or name fields, "
                    "not bare strings. Convert to dict format, e.g. {type: 'eudatatheme', id: '...', name: '...'}."
                ),
            })
            continue

        topic_id = topic.get("id")
        topic_name = topic.get("name")
        topic_type = topic.get("type")
        
        # Check if topic is incomplete
        if not topic_id and not topic_name:
            issues.append({
                "issue_type": "TOPIC_INCOMPLETE",
                "field": f"topics[{idx}]",
                "current_value": topic,
                "suggested_action": "Add id or name to topic",
            })
        elif topic_id and not topic_name:
            issues.append({
                "issue_type": "TOPIC_INCOMPLETE",
                "field": f"topics[{idx}].name",
                "current_value": topic,
                "suggested_action": "Add name to topic",
            })
        elif not topic_type:
            issues.append({
                "issue_type": "TOPIC_INCOMPLETE",
                "field": f"topics[{idx}].type",
                "current_value": topic,
                "suggested_action": "Add type to topic (e.g., 'eudatatheme')",
            })
    
    return issues if issues else None


def check_description_quality(record):
    """Check description quality"""
    issues = []
    description = record.get("description", "")
    
    if not description or not isinstance(description, str):
        return None
    
    description = description.strip()
    
    # Check for very short descriptions (less than 40 characters)
    if len(description) < 40:
        issues.append({
            "issue_type": "SHORT_DESCRIPTION",
            "field": "description",
            "current_value": description[:50] + "..." if len(description) > 50 else description,
            "suggested_action": "Expand description to provide more meaningful information (at least 40 characters)",
        })
    
    return issues if issues else None


def check_uid_id_consistency(record):
    """Check UID and ID consistency"""
    issues = []
    
    uid = record.get("uid")
    record_id = record.get("id")
    
    # Check UID format
    if uid:
        if not is_valid_uid(uid):
            issues.append({
                "issue_type": "INVALID_UID",
                "field": "uid",
                "current_value": uid,
                "suggested_action": "UID should match format 'cdi' or 'temp' followed by 8 digits (e.g., 'cdi00001234' or 'temp00001234')",
            })
    else:
        # UID missing is already caught by check_required_fields, but we can add a specific check
        pass
    
    # Check ID format (should be alphanumeric, no special chars except maybe dashes/underscores)
    if record_id:
        if not isinstance(record_id, str) or len(record_id) == 0:
            issues.append({
                "issue_type": "INVALID_ID",
                "field": "id",
                "current_value": record_id,
                "suggested_action": "ID should be a non-empty string",
            })
        elif not re.match(r'^[a-zA-Z0-9_-]+$', record_id):
            issues.append({
                "issue_type": "INVALID_ID",
                "field": "id",
                "current_value": record_id,
                "suggested_action": "ID should contain only alphanumeric characters, dashes, and underscores",
            })
    
    return issues if issues else None


def check_contact_info(record):
    """Check for missing contact information.

    This is a low-priority advisory rule that focuses on records which are
    active and have at least some restricted access, where explicit contact
    details are more important.
    """
    issues = []
    status = record.get("status")
    access_mode = record.get("access_mode") or []
    owner = record.get("owner", {}) or {}

    if not isinstance(access_mode, list):
        return None

    # Only consider currently active, partially restricted portals
    if status == "active" and "restricted" in access_mode:
        owner_link = owner.get("link")
        if not owner_link:
            issues.append(
                {
                    "issue_type": "MISSING_CONTACT_INFO",
                    "field": "owner.link",
                    "current_value": owner_link,
                    "suggested_action": (
                        "Add a contact or support URL for the organization or portal, "
                        "so users know how to request access or ask questions."
                    ),
                }
            )

    return issues if issues else None


def check_status_directory_uid_consistency(record):
    """Check coherence between record status/uid and its logical directory."""
    issues = []
    directory = record.get("_directory", "entities")
    status = record.get("status")
    uid = record.get("uid")

    # Currently analyze_quality scans verified entities; treat everything as entities
    if directory == "entities":
        if status == "scheduled":
            issues.append(
                {
                    "issue_type": "STATUS_DIRECTORY_MISMATCH",
                    "field": "status",
                    "current_value": status,
                    "suggested_action": (
                        "Move scheduled records to data/scheduled or update status "
                        "to 'active' or 'inactive' for verified entities."
                    ),
                }
            )

    return issues if issues else None


def _load_valid_iso3166_2_codes():
    """Load valid ISO3166-2 subdivision codes from reference CSV. Returns a set of codes."""
    valid = set()
    subregions_csv = get_subregions_csv_path()
    if not os.path.exists(subregions_csv):
        return valid
    try:
        with open(subregions_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = (row.get("code") or "").strip()
                if code:
                    valid.add(code)
    except Exception as e:
        logger.warning(f"Could not load ISO3166-2 codes from {subregions_csv}: {e}")
    return valid


_valid_iso3166_2_codes_cache = None


def _get_valid_iso3166_2_codes():
    """Get cached set of valid ISO3166-2 codes."""
    global _valid_iso3166_2_codes_cache
    if _valid_iso3166_2_codes_cache is None:
        _valid_iso3166_2_codes_cache = _load_valid_iso3166_2_codes()
    return _valid_iso3166_2_codes_cache


def check_subregion_iso3166_2(record):
    """Verify that subregion codes in owner and coverage are valid ISO3166-2 codes."""
    valid_codes = _get_valid_iso3166_2_codes()
    if not valid_codes:
        return None

    issues = []

    def _check_subregion_id(subregion_id, field_path):
        if not subregion_id or not isinstance(subregion_id, str):
            return
        sid = subregion_id.strip()
        if not sid:
            return
        if sid not in valid_codes:
            issues.append({
                "issue_type": "SUBREGION_INVALID_ISO3166_2",
                "field": field_path,
                "current_value": {"subregion_id": sid},
                "suggested_action": (
                    f"Subregion code '{sid}' is not a valid ISO3166-2 code. "
                    "Use a code from the ISO 3166-2 subdivision standard (e.g. US-CA, GB-SCT). "
                    "Reference: data/reference/subregions/ISO3166-2.CSV"
                ),
            })

    # Check owner.location.subregion and owner.location.subdivision
    owner = record.get("owner", {}) or {}
    owner_loc = owner.get("location", {}) or {}
    for key in ("subregion", "subdivision"):
        sr = owner_loc.get(key)
        if isinstance(sr, dict) and sr.get("id"):
            _check_subregion_id(sr.get("id"), f"owner.location.{key}")

    # Check coverage[].location.subregion and coverage[].location.subdivision
    coverage = record.get("coverage", []) or []
    for idx, cov_entry in enumerate(coverage):
        loc = (cov_entry or {}).get("location", {}) or {}
        for key in ("subregion", "subdivision"):
            sr = loc.get(key)
            if isinstance(sr, dict) and sr.get("id"):
                _check_subregion_id(sr.get("id"), f"coverage[{idx}].location.{key}")

    return issues if issues else None


def check_subregion_unk_placeholder(record):
    """Identify records with subregion like '<country_code>-UNK' which is a placeholder, not a real subregion.

    UNK suffix indicates unknown/placeholder subregion. These records should be reviewed and fixed
    by inferring the real subregion (e.g. from link domain, owner name) or moving to Federal.
    """
    issues = []
    file_path = record.get("_file_path", "")
    path_parts = file_path.replace("\\", "/").split("/")

    # Check 1: File path contains {country_code}-UNK (e.g. ES/ES-UNK/opendata/...)
    if len(path_parts) >= 2:
        country_from_path = path_parts[0]
        subregion_from_path = path_parts[1]
        unk_placeholder = f"{country_from_path}-UNK"
        if subregion_from_path == unk_placeholder:
            issues.append({
                "issue_type": "SUBREGION_UNK_PLACEHOLDER",
                "field": "file_path",
                "current_value": {"subregion": subregion_from_path, "path": file_path},
                "suggested_action": (
                    f"Subregion '{unk_placeholder}' is a placeholder (UNK = unknown), not a real ISO3166-2 code. "
                    "Review and fix: infer real subregion from link domain, owner name, or description, "
                    "or move to Federal/ if national-level. See fix_es_unk_subregions.py for reference."
                ),
            })

    # Check 2: owner.location.subregion.id or coverage[].location.subregion.id is XX-UNK
    def _has_unk_subregion(loc):
        if not loc:
            return False
        for key in ("subregion", "subdivision"):
            sr = loc.get(key)
            if isinstance(sr, dict):
                sid = (sr.get("id") or "").strip()
                if sid and sid.endswith("-UNK"):
                    return True
        return False

    owner_loc = (record.get("owner") or {}).get("location") or {}
    if _has_unk_subregion(owner_loc):
        sr = owner_loc.get("subregion") or owner_loc.get("subdivision") or {}
        sid = (sr.get("id") or "").strip()
        issues.append({
            "issue_type": "SUBREGION_UNK_PLACEHOLDER",
            "field": "owner.location.subregion",
            "current_value": {"subregion_id": sid},
            "suggested_action": (
                f"Subregion '{sid}' is a placeholder (UNK = unknown), not a real ISO3166-2 code. "
                "Review and fix: infer real subregion from link domain, owner name, or description, "
                "or use Federal/ if national-level."
            ),
        })

    for idx, cov_entry in enumerate(record.get("coverage") or []):
        loc = (cov_entry or {}).get("location") or {}
        if _has_unk_subregion(loc):
            sr = loc.get("subregion") or loc.get("subdivision") or {}
            sid = (sr.get("id") or "").strip()
            issues.append({
                "issue_type": "SUBREGION_UNK_PLACEHOLDER",
                "field": f"coverage[{idx}].location.subregion",
                "current_value": {"subregion_id": sid},
                "suggested_action": (
                    f"Subregion '{sid}' is a placeholder (UNK = unknown), not a real ISO3166-2 code. "
                    "Review and fix: infer real subregion from link domain, owner name, or description."
                ),
            })

    return issues if issues else None


def check_status_api_status_coherence_extended(record):
    """Check coherence between overall catalog status and api_status."""
    status = record.get("status")
    api_status = record.get("api_status")
    endpoints = record.get("endpoints") or []

    if status is None or api_status is None:
        return None

    issues = []

    if status in {"inactive", "deprecated"} and api_status == "active":
        issues.append(
            {
                "issue_type": "STATUS_API_STATUS_MISMATCH",
                "field": "api_status",
                "current_value": {"status": status, "api_status": api_status},
                "suggested_action": (
                    f"Catalog is {status} but API is marked active; update api_status "
                    "or catalog status to keep them consistent."
                ),
            }
        )

    if status == "active" and api_status == "inactive" and endpoints:
        issues.append(
            {
                "issue_type": "STATUS_API_STATUS_MISMATCH",
                "field": "api_status",
                "current_value": {
                    "status": status,
                    "api_status": api_status,
                    "endpoints": len(endpoints),
                },
                "suggested_action": (
                    "Catalog is active and has endpoints but api_status is 'inactive'; "
                    "verify API availability and update api_status accordingly."
                ),
            }
        )

    return issues if issues else None


def check_title_quality(record):
    """Check title quality and detect placeholder-like names."""
    name = record.get("name")
    link = record.get("link")

    if not isinstance(name, str):
        return None

    title = name.strip()
    if not title:
        return None

    issues = []

    # Very short titles are usually not descriptive
    if len(title) < 5:
        issues.append(
            {
                "issue_type": "PLACEHOLDER_TITLE",
                "field": "name",
                "current_value": title,
                "suggested_action": (
                    "Expand the portal title to be more descriptive than a few characters."
                ),
            }
        )

    # Generic placeholder titles
    placeholder_titles = {
        "DATA PORTAL",
        "OPEN DATA",
        "PORTAL",
        "CATALOG",
        "NOT SPECIFIED",
        "UNKNOWN",
        "N/A",
        "NONE",
        "TBD",
        "PLACEHOLDER",
    }
    if title.upper() in placeholder_titles:
        issues.append(
            {
                "issue_type": "PLACEHOLDER_TITLE",
                "field": "name",
                "current_value": title,
                "suggested_action": (
                    "Replace generic titles like 'Data portal' or 'Open Data' with "
                    "a more specific portal name."
                ),
            }
        )

    # Title that looks like a bare URL/domain or domain+path.
    # urlparse treats [...] as an IPv6 literal, so ISO footnote names like
    # "Congo (the) [h]" must not abort quality analysis.
    parsed_title = None
    try:
        title_as_url = title if "://" in title else f"https://{title}"
        parsed_title = urlparse(title_as_url)
    except ValueError:
        parsed_title = None
    if (
        parsed_title
        and parsed_title.netloc
        and "." in parsed_title.netloc
        and " " not in title
    ):
        issues.append(
            {
                "issue_type": "PLACEHOLDER_TITLE",
                "field": "name",
                "current_value": title,
                "suggested_action": (
                    "Use a human-readable portal title instead of a URL/domain string."
                ),
            }
        )

    # Title equal to normalized host (no human-friendly name)
    if link:
        host = host_from_url(link)
        host_norm = normalize_host_for_id(host)
        if host_norm and title.lower() == host_norm.lower():
            issues.append(
                {
                    "issue_type": "PLACEHOLDER_TITLE",
                    "field": "name",
                    "current_value": title,
                    "suggested_action": (
                        "Use a human-readable portal name instead of just the hostname."
                    ),
                }
            )

        # Title equal to link domain or domain+path
        parsed_link = urlparse(link)
        link_host = (parsed_link.netloc or "").lower()
        link_host_no_www = link_host[4:] if link_host.startswith("www.") else link_host
        link_path = (parsed_link.path or "").strip("/").lower()
        title_norm = title.strip().lower().rstrip("/")
        if link_host_no_www:
            domain_like_values = {link_host, link_host_no_www}
            if link_path:
                domain_like_values.add(f"{link_host_no_www}/{link_path}")
                domain_like_values.add(f"{link_host}/{link_path}")
            if title_norm in domain_like_values:
                issues.append(
                    {
                        "issue_type": "PLACEHOLDER_TITLE",
                        "field": "name",
                        "current_value": title,
                        "suggested_action": (
                            "Replace domain/path-based title with a descriptive portal name."
                        ),
                    }
                )

    return issues if issues else None


def check_rights_completeness(record):
    """Check that the rights object is not only partially populated."""
    rights = record.get("rights")

    if not isinstance(rights, dict):
        return None

    keys_present = [
        key for key in ("license_id", "license_name", "license_url") if rights.get(key)
    ]

    # Single-field rights objects are often incomplete and ambiguous
    if 0 < len(keys_present) < 2:
        return {
            "issue_type": "RIGHTS_INCOMPLETE",
            "field": "rights",
            "current_value": rights,
            "suggested_action": (
                "Add complementary license fields (id, name, and/or url) to make rights "
                "information complete and unambiguous."
            ),
        }

    return None


def check_access_mode_values(record):
    """Validate access_mode values against schema allowed list."""
    issues = []
    access_mode = record.get("access_mode", [])
    if not isinstance(access_mode, list):
        return None
    for idx, val in enumerate(access_mode):
        if isinstance(val, str) and val.strip().lower() not in ACCESS_MODE_ALLOWED:
            issues.append({
                "issue_type": "INVALID_ACCESS_MODE",
                "field": f"access_mode[{idx}]",
                "current_value": val,
                "suggested_action": (
                    f"Use one of: {', '.join(sorted(ACCESS_MODE_ALLOWED))}"
                ),
            })
    return issues if issues else None


def check_catalog_type_values(record):
    """Validate catalog_type against allowed values."""
    catalog_type = record.get("catalog_type")
    if not catalog_type or not isinstance(catalog_type, str):
        return None
    if catalog_type.strip() not in CATALOG_TYPE_ALLOWED:
        return {
            "issue_type": "INVALID_CATALOG_TYPE",
            "field": "catalog_type",
            "current_value": catalog_type,
            "suggested_action": (
                f"Use one of: {', '.join(sorted(CATALOG_TYPE_ALLOWED))}"
            ),
        }
    return None


def check_status_values(record):
    """Validate status against allowed values."""
    status = record.get("status")
    if not status or not isinstance(status, str):
        return None
    if status.strip().lower() not in STATUS_ALLOWED:
        return {
            "issue_type": "INVALID_STATUS",
            "field": "status",
            "current_value": status,
            "suggested_action": (
                f"Use one of: {', '.join(sorted(STATUS_ALLOWED))}"
            ),
        }
    return None


def check_api_status_values(record):
    """Validate api_status when present (active, inactive, uncertain)."""
    api_status = record.get("api_status")
    if api_status is None or api_status == "":
        return None
    if not isinstance(api_status, str):
        return None
    if api_status.strip().lower() not in API_STATUS_ALLOWED:
        return {
            "issue_type": "INVALID_API_STATUS",
            "field": "api_status",
            "current_value": api_status,
            "suggested_action": (
                f"Use one of: {', '.join(sorted(API_STATUS_ALLOWED))}"
            ),
        }
    return None


def check_trust_score_bounds(record):
    """Validate trust_score is 0-100 when present."""
    trust_score = record.get("trust_score")
    if trust_score is None:
        return None
    try:
        val = float(trust_score)
        if val < 0 or val > 100:
            return {
                "issue_type": "TRUST_SCORE_OUT_OF_BOUNDS",
                "field": "trust_score",
                "current_value": trust_score,
                "suggested_action": "trust_score must be between 0 and 100",
            }
    except (TypeError, ValueError):
        return {
            "issue_type": "TRUST_SCORE_OUT_OF_BOUNDS",
            "field": "trust_score",
            "current_value": trust_score,
            "suggested_action": "trust_score must be a number between 0 and 100",
        }
    return None


def _validate_url_format(url, field_path, issue_type):
    """Helper to validate URL format. Returns issue dict or None."""
    if not url or not isinstance(url, str) or not url.strip():
        return None
    try:
        parsed = urlparse(url.strip())
        if not parsed.scheme or not parsed.netloc:
            return {
                "issue_type": issue_type,
                "field": field_path,
                "current_value": url,
                "suggested_action": f"Fix URL format: {url}",
            }
    except Exception:
        return {
            "issue_type": issue_type,
            "field": field_path,
            "current_value": url,
            "suggested_action": f"Fix URL format: {url}",
        }
    return None


def score_duplicate_keeper(meta):
    """Higher score = preferred keeper when resolving duplicate link groups."""
    link = meta.get("link") or ""
    file_path = (meta.get("file_path") or "").replace("\\", "/")
    score = 0
    try:
        parsed = urlparse(link)
    except Exception:
        parsed = None

    if parsed:
        if (parsed.scheme or "").lower() == "https":
            score += 100
        host = (parsed.hostname or "").lower()
        if host and not host.startswith("www."):
            score += 50
        # Prefer cleaner shorter paths among equivalent hosts
        score -= min(len(parsed.path or ""), 40)

    normalized_path = file_path.lower()
    if normalized_path.startswith("unknown/") or "/unknown/" in normalized_path:
        score -= 80
    if "/federal/" in f"/{normalized_path}":
        score += 5
    # Stable tie-breaker
    score -= len(file_path)
    return score


def choose_duplicate_keeper(metas):
    """Pick the preferred record to keep from a duplicate group."""
    if not metas:
        return None
    return max(metas, key=score_duplicate_keeper)


def check_identifier_urls(record):
    """Validate identifier URLs when present."""
    issues = []
    identifiers = record.get("identifiers", [])
    for idx, identifier in enumerate(identifiers):
        if isinstance(identifier, dict) and identifier.get("url"):
            issue = _validate_url_format(
                identifier["url"],
                f"identifiers[{idx}].url",
                "INVALID_IDENTIFIER_URL",
            )
            if issue:
                issues.append(issue)
    return issues if issues else None


def check_rights_urls(record):
    """Validate rights URLs (tos_url, privacy_policy_url, license_url) when present."""
    issues = []
    rights = record.get("rights", {})
    if not isinstance(rights, dict):
        return None
    for key in ("tos_url", "privacy_policy_url", "license_url"):
        url = rights.get(key)
        if url:
            issue = _validate_url_format(
                url,
                f"rights.{key}",
                "INVALID_RIGHTS_URL",
            )
            if issue:
                issues.append(issue)
    return issues if issues else None


def check_catalog_type_directory(record):
    """Check file path catalog_type subdir matches catalog_type field."""
    file_path = record.get("_file_path", "")
    catalog_type = record.get("catalog_type")
    if not file_path or not catalog_type or not isinstance(catalog_type, str):
        return None
    path_parts = file_path.replace("\\", "/").split("/")
    if len(path_parts) < 2:
        return None
    # Path can be {country}/{catalog_type_dir}/{id}.yaml or {country}/{admin_dir}/{catalog_type_dir}/{id}.yaml
    # The catalog_type dir is always the parent of the filename (second-to-last part)
    actual_subdir = path_parts[-2]
    expected_subdir = MAP_CATALOG_TYPE_SUBDIR.get(catalog_type.strip())
    if not expected_subdir:
        return None
    if actual_subdir != expected_subdir:
        return {
            "issue_type": "CATALOG_TYPE_DIRECTORY_MISMATCH",
            "field": "catalog_type",
            "current_value": {
                "catalog_type": catalog_type,
                "file_path": file_path,
                "actual_subdir": actual_subdir,
                "expected_subdir": expected_subdir,
            },
            "suggested_action": (
                f"File is in '{actual_subdir}/' but catalog_type '{catalog_type}' "
                f"maps to '{expected_subdir}/'. Move file to {expected_subdir}/ or update catalog_type."
            ),
        }
    return None


# Special country/region codes valid in the registry (not ISO 3166-1 alpha-2)
_VALID_COUNTRY_SPECIAL = frozenset({
    "UNKNOWN", "WORLD", "EU", "AFRICA", "ASEAN", "CARIBBEAN", "LATINAMERICA", "OCEANIA",
    "INTERNATIONAL", "AMERICAS", "CENTRALAMERICA", "XK",
})
# Common abbreviations accepted as valid (e.g. UK for GB)
_VALID_COUNTRY_ABBREVIATIONS = frozenset({"UK"})


def _get_valid_country_codes():
    """Load valid ISO 3166-1 alpha-2 codes from countries.csv plus special codes.
    Cached at module level to avoid re-reading the CSV on every record.
    """
    cache = getattr(_get_valid_country_codes, "_cache", None)
    if cache is not None:
        return cache
    valid = set()
    countries_csv = os.path.join(_REPO_ROOT, "data", "reference", "countries.csv")
    try:
        with open(countries_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                alpha2 = (row.get("alpha2") or "").strip().upper()
                if len(alpha2) == 2 and alpha2.isalpha():
                    valid.add(alpha2)
    except (OSError, csv.Error) as e:
        logger.warning("Could not load countries.csv for INVALID_COUNTRY_CODE rule: %s", e)
        valid = set(k.upper() for k in COUNTRIES.keys()) if COUNTRIES else set()
    valid.update(_VALID_COUNTRY_SPECIAL)
    valid.update(_VALID_COUNTRY_ABBREVIATIONS)
    _get_valid_country_codes._cache = frozenset(valid)
    return _get_valid_country_codes._cache


def _value_type_name(value):
    """Return a stable type label for nested-field quality issues."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _invalid_nested_type_issue(field, value, expected, suggested_action):
    display = value
    if isinstance(value, (dict, list)):
        display = _value_type_name(value)
    return {
        "issue_type": "INVALID_NESTED_TYPE",
        "field": field,
        "current_value": {
            "value": display,
            "python_type": _value_type_name(value),
            "expected": expected,
        },
        "suggested_action": suggested_action,
    }


def _country_id_type_suggestion(value, country_name, field):
    if isinstance(value, bool):
        if str(country_name or "").strip().lower() == "norway":
            return (
                "Unquoted YAML 1.1 country code NO is parsed as boolean false. "
                "Set this field to the quoted string 'NO'."
            )
        return (
            f"{field} must be a string, not a boolean. Quote YAML 1.1 "
            "boolean-looking codes such as NO (Norway): id: 'NO'."
        )
    if isinstance(value, int):
        return (
            f"{field} must be a string, not an integer. Quote it as '{value}'."
        )
    return (
        f"{field} must be a string, got {_value_type_name(value)}."
    )


def check_nested_field_types(record):
    """Flag nested values whose Python types mix STRUCT/LIST inference in DuckDB/Parquet.

    Identifier-like leaves (country, macroregion, tags, langs, topics, software)
    must be strings. YAML 1.1 parses unquoted NO/YES/true/false as booleans and
    unquoted numbers as integers; those mixes must not reach exports.
    """
    issues = []

    def add(field, value, expected, action):
        issues.append(
            _invalid_nested_type_issue(field, value, expected, action)
        )

    def expect_str(value, field, extra=None):
        if value is None:
            return
        if isinstance(value, str):
            return
        add(
            field,
            value,
            "string",
            extra or f"{field} must be a string, got {_value_type_name(value)}.",
        )

    def expect_int(value, field):
        if value is None:
            return
        if isinstance(value, bool) or not isinstance(value, int):
            add(
                field,
                value,
                "integer",
                f"{field} must be an integer, got {_value_type_name(value)}.",
            )

    def expect_bool(value, field):
        if value is None:
            return
        if not isinstance(value, bool):
            add(
                field,
                value,
                "boolean",
                f"{field} must be a boolean, got {_value_type_name(value)}.",
            )

    def expect_named_ref(obj, field, *, country=False, m49=False):
        if obj is None:
            return
        if not isinstance(obj, dict):
            add(
                field,
                obj,
                "object",
                f"{field} must be an object with string id and name.",
            )
            return
        ident = obj.get("id")
        name = obj.get("name")
        if country:
            expect_str(
                ident,
                f"{field}.id",
                _country_id_type_suggestion(ident, name, f"{field}.id"),
            )
        elif m49 and ident is not None and not isinstance(ident, str):
            expect_str(
                ident,
                f"{field}.id",
                (
                    f"{field}.id must be a quoted UN M49 string "
                    f"(e.g. id: '{ident}'), not {_value_type_name(ident)}."
                ),
            )
        else:
            expect_str(ident, f"{field}.id")
        expect_str(name, f"{field}.name")

    def expect_str_list(value, field, *, tags=False):
        if value is None:
            return
        if not isinstance(value, list):
            add(
                field,
                value,
                "list of strings",
                f"{field} must be a list of strings, got {_value_type_name(value)}.",
            )
            return
        for idx, item in enumerate(value):
            item_field = f"{field}[{idx}]"
            if isinstance(item, str):
                continue
            if tags and isinstance(item, dict) and set(item.keys()) == {"tag"}:
                tag_val = item.get("tag")
                add(
                    item_field,
                    item,
                    "string",
                    (
                        "Tags must be strings, not mappings. "
                        f"Use '{tag_val}' instead of '{{tag: {tag_val}}}'."
                        if isinstance(tag_val, str)
                        else "Tags must be strings, not mappings."
                    ),
                )
                continue
            if tags and isinstance(item, int) and not isinstance(item, bool):
                add(
                    item_field,
                    item,
                    "string",
                    f"Quote numeric tags as strings: '{item}'. Unquoted {item} is an integer.",
                )
                continue
            add(
                item_field,
                item,
                "string",
                f"{item_field} must be a string, got {_value_type_name(item)}.",
            )

    expect_str_list(record.get("access_mode"), "access_mode")
    expect_str_list(record.get("content_types"), "content_types")
    expect_str_list(record.get("tags"), "tags", tags=True)
    expect_bool(record.get("api"), "api")

    software = record.get("software")
    if software is not None:
        if not isinstance(software, dict):
            add(
                "software",
                software,
                "object",
                "software must be an object with string id and name.",
            )
        else:
            expect_str(software.get("id"), "software.id")
            expect_str(software.get("name"), "software.name")

    owner = record.get("owner")
    if isinstance(owner, dict):
        expect_str(owner.get("name"), "owner.name")
        expect_str(owner.get("type"), "owner.type")
        loc = owner.get("location")
        if isinstance(loc, dict):
            expect_named_ref(loc.get("country"), "owner.location.country", country=True)
            expect_int(loc.get("level"), "owner.location.level")
            expect_named_ref(loc.get("subregion"), "owner.location.subregion")
            expect_named_ref(
                loc.get("macroregion"), "owner.location.macroregion", m49=True
            )
        elif loc is not None:
            add(
                "owner.location",
                loc,
                "object",
                "owner.location must be an object.",
            )
    elif owner is not None:
        add("owner", owner, "object", "owner must be an object.")

    coverage = record.get("coverage")
    if coverage is not None:
        if not isinstance(coverage, list):
            add(
                "coverage",
                coverage,
                "list",
                "coverage must be a list of location objects.",
            )
        else:
            for idx, entry in enumerate(coverage):
                prefix = f"coverage[{idx}]"
                if not isinstance(entry, dict):
                    add(
                        prefix,
                        entry,
                        "object",
                        f"{prefix} must be an object with a location.",
                    )
                    continue
                loc = entry.get("location")
                if loc is None:
                    continue
                if not isinstance(loc, dict):
                    add(
                        f"{prefix}.location",
                        loc,
                        "object",
                        f"{prefix}.location must be an object.",
                    )
                    continue
                expect_named_ref(
                    loc.get("country"), f"{prefix}.location.country", country=True
                )
                expect_int(loc.get("level"), f"{prefix}.location.level")
                expect_named_ref(
                    loc.get("macroregion"),
                    f"{prefix}.location.macroregion",
                    m49=True,
                )
                expect_named_ref(
                    loc.get("subregion"), f"{prefix}.location.subregion"
                )

    langs = record.get("langs")
    if langs is not None:
        if not isinstance(langs, list):
            add("langs", langs, "list", "langs must be a list of {id, name} objects.")
        else:
            for idx, lang in enumerate(langs):
                expect_named_ref(lang, f"langs[{idx}]")

    topics = record.get("topics")
    if topics is not None:
        if not isinstance(topics, list):
            add("topics", topics, "list", "topics must be a list of objects.")
        else:
            for idx, topic in enumerate(topics):
                field = f"topics[{idx}]"
                if not isinstance(topic, dict):
                    add(
                        field,
                        topic,
                        "object",
                        f"{field} must be an object with string type, id, and name.",
                    )
                    continue
                expect_str(topic.get("id"), f"{field}.id")
                expect_str(topic.get("name"), f"{field}.name")
                expect_str(topic.get("type"), f"{field}.type")

    endpoints = record.get("endpoints")
    if endpoints is not None:
        if not isinstance(endpoints, list):
            add("endpoints", endpoints, "list", "endpoints must be a list of objects.")
        else:
            for idx, endpoint in enumerate(endpoints):
                field = f"endpoints[{idx}]"
                if not isinstance(endpoint, dict):
                    add(
                        field,
                        endpoint,
                        "object",
                        f"{field} must be an object with string type and url.",
                    )
                    continue
                expect_str(endpoint.get("type"), f"{field}.type")
                expect_str(endpoint.get("url"), f"{field}.url")
                expect_str(endpoint.get("version"), f"{field}.version")
                expect_str(endpoint.get("url_pattern"), f"{field}.url_pattern")

    identifiers = record.get("identifiers")
    if identifiers is not None:
        if not isinstance(identifiers, list):
            add(
                "identifiers",
                identifiers,
                "list",
                "identifiers must be a list of objects.",
            )
        else:
            for idx, ident in enumerate(identifiers):
                field = f"identifiers[{idx}]"
                if not isinstance(ident, dict):
                    add(
                        field,
                        ident,
                        "object",
                        f"{field} must be an object with string id and value.",
                    )
                    continue
                expect_str(ident.get("id"), f"{field}.id")
                expect_str(ident.get("value"), f"{field}.value")
                expect_str(ident.get("url"), f"{field}.url")

    props = record.get("properties")
    if props is not None:
        if not isinstance(props, dict):
            add("properties", props, "object", "properties must be an object.")
        else:
            for bool_key in (
                "has_doi",
                "is_national",
                "transferable_topics",
                "transferable_location",
                "unfinished",
            ):
                expect_bool(props.get(bool_key), f"properties.{bool_key}")
            expect_int(
                props.get("dataset_count_reported"),
                "properties.dataset_count_reported",
            )
            expect_str(props.get("invenio-filters"), "properties.invenio-filters")
            expect_str(props.get("base_last_seen"), "properties.base_last_seen")

    return issues if issues else None


def check_country_codes(record):
    """Validate owner and coverage country.id against ISO 3166-1 codes from countries.csv."""
    issues = []
    valid_countries = _get_valid_country_codes()

    def _check_country_id(country_id, field_path):
        if not isinstance(country_id, str):
            return
        sid = country_id.strip().upper()
        if not sid:
            return
        if sid not in valid_countries:
            issues.append({
                "issue_type": "INVALID_COUNTRY_CODE",
                "field": field_path,
                "current_value": {"country_id": country_id},
                "suggested_action": (
                    f"Country code '{sid}' is not in the known ISO 3166-1 list. "
                    "Use a valid alpha-2 code from countries.csv (e.g. US, GB, FR)."
                ),
            })

    owner = record.get("owner", {}) or {}
    owner_country = (owner.get("location") or {}).get("country") or {}
    if owner_country:
        _check_country_id(owner_country.get("id"), "owner.location.country.id")

    for idx, cov_entry in enumerate(record.get("coverage") or []):
        loc = (cov_entry or {}).get("location") or {}
        country = loc.get("country") or {}
        if country:
            _check_country_id(country.get("id"), f"coverage[{idx}].location.country.id")

    return issues if issues else None


def _get_country_id_to_name():
    """Load country code -> canonical name mapping. Uses COUNTRIES first, then countries.csv."""
    cache = getattr(_get_country_id_to_name, "_cache", None)
    if cache is not None:
        return cache
    mapping = dict(COUNTRIES)  # Start with project constants
    countries_csv = os.path.join(_REPO_ROOT, "data", "reference", "countries.csv")
    try:
        with open(countries_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                alpha2 = (row.get("alpha2") or "").strip().upper()
                name = (row.get("name") or "").strip()
                if len(alpha2) == 2 and alpha2.isalpha() and name and alpha2 not in mapping:
                    mapping[alpha2] = name
    except (OSError, csv.Error) as e:
        logger.warning("Could not load countries.csv for country name consistency: %s", e)
    _get_country_id_to_name._cache = mapping
    return _get_country_id_to_name._cache


def _get_subregion_code_to_name():
    """Load subregion code -> canonical name from ISO 3166-2 reference CSV."""
    cache = getattr(_get_subregion_code_to_name, "_cache", None)
    if cache is not None:
        return cache
    mapping = {}
    subregions_csv = get_subregions_csv_path()
    if not os.path.exists(subregions_csv):
        _get_subregion_code_to_name._cache = mapping
        return mapping
    try:
        with open(subregions_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = (row.get("code") or "").strip()
                name = (row.get("subdivision_name") or "").strip()
                if code and name:
                    mapping[code] = name
    except (OSError, csv.Error) as e:
        logger.warning("Could not load subregions CSV for name consistency: %s", e)
    _get_subregion_code_to_name._cache = mapping
    return _get_subregion_code_to_name._cache


def _names_match(got, expected):
    """Case-insensitive comparison for name consistency."""
    if not got or not expected:
        return False
    return str(got).strip().lower() == str(expected).strip().lower()


def check_country_subregion_name_consistency(record):
    """Verify that country and subregion names match their canonical IDs."""
    issues = []
    country_names = _get_country_id_to_name()
    subregion_names = _get_subregion_code_to_name()

    def _check_country(country, field_path):
        if not country or not isinstance(country, dict):
            return
        cid = (country.get("id") or "").strip()
        cname = (country.get("name") or "").strip()
        if not cid or not cname:
            return
        cid_upper = cid.upper()
        canonical = country_names.get(cid_upper) or country_names.get(cid)
        if canonical and not _names_match(cname, canonical):
            issues.append({
                "issue_type": "COUNTRY_NAME_ID_MISMATCH",
                "field": f"{field_path}.name",
                "current_value": {"country_id": cid, "name": cname, "expected": canonical},
                "suggested_action": (
                    f"Country code '{cid}' has canonical name '{canonical}'. "
                    f"Update name from '{cname}' to '{canonical}' for consistency."
                ),
            })

    def _check_subregion_id_name(sr, field_path):
        if not sr or not isinstance(sr, dict):
            return
        sid = (sr.get("id") or "").strip()
        sname = (sr.get("name") or "").strip()
        if not sid or not sname:
            return
        canonical = subregion_names.get(sid)
        if canonical and not _names_match(sname, canonical):
            issues.append({
                "issue_type": "SUBREGION_NAME_ID_MISMATCH",
                "field": f"{field_path}.name",
                "current_value": {"subregion_id": sid, "name": sname, "expected": canonical},
                "suggested_action": (
                    f"Subregion code '{sid}' has canonical name '{canonical}'. "
                    f"Update name from '{sname}' to '{canonical}' for consistency."
                ),
            })

    # Check owner.location.country
    owner = record.get("owner", {}) or {}
    owner_loc = owner.get("location", {}) or {}
    owner_country = owner_loc.get("country")
    if owner_country:
        _check_country(owner_country, "owner.location.country")

    # Check owner.location.subregion and subdivision
    for key in ("subregion", "subdivision"):
        sr = owner_loc.get(key)
        if sr:
            _check_subregion_id_name(sr, f"owner.location.{key}")

    # Check coverage[].location.country and subregion
    for idx, cov_entry in enumerate(record.get("coverage") or []):
        loc = (cov_entry or {}).get("location") or {}
        country = loc.get("country")
        if country:
            _check_country(country, f"coverage[{idx}].location.country")
        for key in ("subregion", "subdivision"):
            sr = loc.get(key)
            if sr:
                _check_subregion_id_name(sr, f"coverage[{idx}].location.{key}")

    return issues if issues else None


def check_unknown_country_macroregion(record):
    """Flag when country or macroregion is set to Unknown - should be replaced with real data."""
    issues = []
    UNKNOWN_VAL = "Unknown"

    def _is_unknown(val):
        return val and str(val).strip() == UNKNOWN_VAL

    def _add_issue(field_path, current_value, suggested_action):
        issues.append({
            "issue_type": "UNKNOWN_COUNTRY_OR_MACROREGION",
            "field": field_path,
            "current_value": current_value,
            "suggested_action": suggested_action,
        })

    # Owner location
    owner = record.get("owner", {}) or {}
    owner_loc = owner.get("location") or {}
    owner_country = owner_loc.get("country") or {}
    if owner_country:
        cid = owner_country.get("id")
        cname = owner_country.get("name")
        if _is_unknown(cid):
            _add_issue(
                "owner.location.country.id",
                {"country_id": cid},
                "Replace 'Unknown' with a valid ISO 3166-1 alpha-2 country code.",
            )
        if _is_unknown(cname):
            _add_issue(
                "owner.location.country.name",
                {"country_name": cname},
                "Replace 'Unknown' with the actual country name.",
            )

    # Coverage locations
    for idx, cov_entry in enumerate(record.get("coverage") or []):
        loc = (cov_entry or {}).get("location") or {}
        country = loc.get("country") or {}
        if country:
            cid = country.get("id")
            cname = country.get("name")
            if _is_unknown(cid):
                _add_issue(
                    f"coverage[{idx}].location.country.id",
                    {"country_id": cid},
                    "Replace 'Unknown' with a valid ISO 3166-1 alpha-2 country code.",
                )
            if _is_unknown(cname):
                _add_issue(
                    f"coverage[{idx}].location.country.name",
                    {"country_name": cname},
                    "Replace 'Unknown' with the actual country name.",
                )
        macroregion = loc.get("macroregion") or {}
        if macroregion:
            mid = macroregion.get("id")
            mname = macroregion.get("name")
            if _is_unknown(mid):
                _add_issue(
                    f"coverage[{idx}].location.macroregion.id",
                    {"macroregion_id": mid},
                    "Replace 'Unknown' with a valid macroregion code (e.g. World, Africa, Europe).",
                )
            if _is_unknown(mname):
                _add_issue(
                    f"coverage[{idx}].location.macroregion.name",
                    {"macroregion_name": mname},
                    "Replace 'Unknown' with the actual macroregion name.",
                )

    return issues if issues else None


def _load_owner_type_vocab():
    """Load canonical owner types and synonym map from reference YAML (cached)."""
    cache = getattr(_load_owner_type_vocab, "_cache", None)
    if cache is not None:
        return cache
    path = os.path.join(_REPO_ROOT, "data", "reference", "owner_types.yaml")
    canonical = set()
    synonyms = {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.load(f, Loader=Loader) or {}
        for item in data.get("canonical") or []:
            if isinstance(item, str) and item.strip():
                canonical.add(item.strip())
        raw_syn = data.get("synonyms") or {}
        if isinstance(raw_syn, dict):
            for src, dst in raw_syn.items():
                if isinstance(src, str) and isinstance(dst, str):
                    synonyms[src.strip()] = dst.strip()
    except (OSError, yaml.YAMLError) as e:
        logger.warning("Could not load owner_types.yaml: %s", e)
    _load_owner_type_vocab._cache = (frozenset(canonical), dict(synonyms))
    return _load_owner_type_vocab._cache


def check_owner_type_values(record):
    """Validate owner.type against canonical vocabulary and synonym map."""
    owner = record.get("owner") or {}
    owner_type = owner.get("type")
    if not owner_type or not isinstance(owner_type, str):
        return None
    value = owner_type.strip()
    if not value or value == "Unknown":
        # Presence/placeholder handled by check_owner_info
        return None

    canonical, synonyms = _load_owner_type_vocab()
    if not canonical:
        return None
    if value in canonical:
        return None
    if value in synonyms:
        return {
            "issue_type": "OWNER_TYPE_NONCANONICAL",
            "field": "owner.type",
            "current_value": {"owner_type": value, "canonical": synonyms[value]},
            "suggested_action": (
                f"Replace owner.type '{value}' with canonical '{synonyms[value]}'."
            ),
        }
    return {
        "issue_type": "INVALID_OWNER_TYPE",
        "field": "owner.type",
        "current_value": value,
        "suggested_action": (
            "Use a canonical owner.type from data/reference/owner_types.yaml "
            f"(e.g. {', '.join(sorted(canonical)[:5])}, ...)."
        ),
    }


def check_path_country_consistency(record):
    """Verify file-path country directory matches owner/coverage country metadata."""
    file_path = record.get("_file_path") or ""
    parts = file_path.replace("\\", "/").split("/")
    if len(parts) < 2:
        return None
    path_country = parts[0].strip()
    if not path_country:
        return None
    path_upper = path_country.upper()
    if path_upper in PATH_COUNTRY_ALLOWLIST:
        return None

    metadata_countries = set()
    owner = record.get("owner") or {}
    owner_country = ((owner.get("location") or {}).get("country") or {}).get("id")
    if owner_country:
        metadata_countries.add(str(owner_country).strip().upper())
    for cov in record.get("coverage") or []:
        cid = (((cov or {}).get("location") or {}).get("country") or {}).get("id")
        if cid:
            metadata_countries.add(str(cid).strip().upper())
    metadata_countries.discard("")
    metadata_countries.discard("UNKNOWN")
    if not metadata_countries:
        return None

    if path_upper in metadata_countries:
        return None
    alias = PATH_COUNTRY_ALIASES.get(path_upper)
    if alias and alias in metadata_countries:
        return None

    return {
        "issue_type": "PATH_COUNTRY_MISMATCH",
        "field": "file_path",
        "current_value": {
            "path_country": path_country,
            "metadata_countries": sorted(metadata_countries),
            "file_path": file_path,
        },
        "suggested_action": (
            f"File is under '{path_country}/' but owner/coverage countries are "
            f"{sorted(metadata_countries)}. Move the file or correct country metadata."
        ),
    }


# Priority mapping for issue types
ISSUE_PRIORITY_MAP = {
    "CRITICAL": [
        "MISSING_REQUIRED_FIELD",
        "INVALID_URL",
        "INVALID_OWNER_URL",
        "INVALID_ENDPOINT_URL",
        "INVALID_UID",
        "INVALID_ID",
        "CATALOG_SOFTWARE_MISMATCH",
        "DUPLICATE_RECORD_ID",
        "INVALID_NESTED_TYPE",
    ],
    "IMPORTANT": [
        "MISSING_OWNER_NAME",
        "MISSING_OWNER_TYPE",
        "MISSING_OWNER_LOCATION",
        "OWNER_LOCATION_SUBREGION_REQUIRED",
        "MISSING_COVERAGE",
        "PLACEHOLDER_CATALOG_TYPE",
        "PLACEHOLDER_STATUS",
        "PLACEHOLDER_SOFTWARE",
        "INCOMPLETE_IDENTIFIER",
        "INCONSISTENT_LICENSE",
        "API_STATUS_MISMATCH",
        "MISSING_API_STATUS",
        "SOFTWARE_ID_UNKNOWN",
        "SOFTWARE_NAME_MISMATCH",
        "COVERAGE_NORMALIZATION",
        "COVERAGE_LEVEL_NONSTANDARD",
        "OWNER_LEVEL_MISSING",
        "GOV_COVERAGE_COUNTRY_MISMATCH",
        "STATUS_DIRECTORY_MISMATCH",
        "OWNER_SUBREGION_FEDERAL_DIRECTORY_MISMATCH",
        "SUBREGION_INVALID_ISO3166_2",
        "SUBREGION_UNK_PLACEHOLDER",
        "UNKNOWN_COUNTRY_OR_MACROREGION",
        "INVALID_ACCESS_MODE",
        "INVALID_CATALOG_TYPE",
        "INVALID_STATUS",
        "CATALOG_TYPE_DIRECTORY_MISMATCH",
        "DUPLICATE_LINK",
        "DUPLICATE_LINK_NORMALIZED",
        "DUPLICATE_IDENTIFIER_URL_NORMALIZED",
        "MISSING_ENDPOINTS",
        "INVALID_OWNER_TYPE",
    ],
    "MEDIUM": [
        "MISSING_DESCRIPTION",
        "MISSING_LANGS",
        "MISSING_CONTENT_TYPES",
        "MISSING_ACCESS_MODE",
        "INVALID_LANGUAGE",
        "SHORT_DESCRIPTION",
        "TAG_HYGIENE",
        "TOPIC_INCOMPLETE",
        "STATUS_API_STATUS_MISMATCH",
        "RIGHTS_INCOMPLETE",
        "PLACEHOLDER_TITLE",
        "PLACEHOLDER_OWNER_NAME",
        "INVALID_API_STATUS",
        "TRUST_SCORE_OUT_OF_BOUNDS",
        "INVALID_IDENTIFIER_URL",
        "INVALID_RIGHTS_URL",
        "INVALID_CATALOG_EXPORT_URL",
        "INVALID_COUNTRY_CODE",
        "COUNTRY_NAME_ID_MISMATCH",
        "SUBREGION_NAME_ID_MISMATCH",
        "OWNER_TYPE_NONCANONICAL",
        "PATH_COUNTRY_MISMATCH",
        "IS_NATIONAL_AGENCY_OR_TOPIC",
        "ENDPOINT_TYPE_ALIAS",
        "IS_NATIONAL_EXCESS",
        "TOPIC_TYPE_NONCANONICAL",
        "BOILERPLATE_DESCRIPTION",
    ],
    "LOW": [
        "MISSING_TOPICS",
        "MISSING_TAGS",
        "MISSING_OWNER_LINK",
        "DUPLICATE_TAGS",
        "DUPLICATE_COVERAGE",
        "MISSING_CONTACT_INFO",
        "TOPIC_SCHEMA_VIOLATION",
        "LANGUAGE_NAME_NONCANONICAL",
        "LANGUAGE_CODE_UNKNOWN",
        "ACCESS_MODE_NONPREFERRED",
        "CONTENT_TYPE_NONCANONICAL",
        "MISSING_RIGHTS",
    ],
}

# Reverse mapping for quick lookup
PRIORITY_BY_ISSUE_TYPE = {}
for priority, issue_types in ISSUE_PRIORITY_MAP.items():
    for issue_type in issue_types:
        PRIORITY_BY_ISSUE_TYPE[issue_type] = priority


def extract_country_codes(record):
    """Extract country codes from a record.
    Returns a list of country codes (can be multiple if record has multiple coverage entries).
    """
    country_codes = []
    
    # Try owner location first
    owner = record.get("owner", {})
    if owner and owner.get("location") and owner["location"].get("country"):
        country_id = owner["location"]["country"].get("id")
        if country_id and country_id not in country_codes:
            country_codes.append(country_id)
    
    # Try coverage locations
    coverage = record.get("coverage", [])
    for cov_entry in coverage:
        if cov_entry.get("location") and cov_entry["location"].get("country"):
            country_id = cov_entry["location"]["country"].get("id")
            if country_id and country_id not in country_codes:
                country_codes.append(country_id)
    
    # If no country found, return ["UNKNOWN"]
    return country_codes if country_codes else ["UNKNOWN"]


def get_priority_level(issue_type):
    """Get priority level for an issue type."""
    # Software-expected endpoints are enrichment debt (MEDIUM), not integrity.
    if issue_type and issue_type.startswith("SOFTWARE_EXPECTED_ENDPOINTS_MISSING"):
        return "MEDIUM"
    return PRIORITY_BY_ISSUE_TYPE.get(issue_type, "MEDIUM")


# Helper utilities for validation
def is_valid_uid(uid):
    """Check if UID matches expected format: cdi or temp followed by 8 digits"""
    if not uid or not isinstance(uid, str):
        return False
    return bool(re.match(r'^(cdi|temp)\d{8}$', uid))


def is_valid_language(lang):
    """Check if language entry has required id and name fields"""
    if not isinstance(lang, dict):
        return False
    return bool(lang.get("id") and lang.get("name"))


def get_software_map():
    """Load software definitions for validation from YAML, with JSONL fallback."""
    software_map = {}
    try:
        from constants import iter_software_yaml_records

        for _, row in iter_software_yaml_records():
            software_id = row.get("id")
            if not software_id:
                continue
            software_map[software_id] = {
                "id": software_id,
                "name": row.get("name", ""),
                "has_api": row.get("has_api"),
            }
    except Exception:
        software_map = {}
    if software_map:
        return software_map
    try:
        software_data = load_jsonl(os.path.join(DATASETS_DIR, "software.jsonl"))
        for row in software_data:
            software_map[row["id"]] = {
                "id": row["id"],
                "name": row.get("name", ""),
                "has_api": row.get("has_api"),
            }
    except Exception:
        pass
    return software_map


# Cache software map
_software_map_cache = None

def get_cached_software_map():
    """Get cached software map"""
    global _software_map_cache
    if _software_map_cache is None:
        _software_map_cache = get_software_map()
    return _software_map_cache


# Fix command helper functions
def calculate_file_hash(file_path: str) -> Optional[str]:
    """Calculate MD5 hash of a file."""
    try:
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    except Exception as e:
        logger.debug(f"Error calculating hash for {file_path}: {e}")
        return None


def build_prompt(record: Dict[str, Any]) -> str:
    """Build a simple, effective prompt for cursor-agent."""
    record_id = record.get('record_id', 'unknown')
    file_path = record.get('file_path', '')
    issues = record.get('issues', [])
    
    prompt_parts = [
        f"Fix all data quality issues for record {record_id} in file {file_path}.",
        "",
        f"Issues to fix ({len(issues)} total):"
    ]
    
    for issue in issues:
        issue_type = issue.get('issue_type', '')
        field = issue.get('field', '')
        action = issue.get('suggested_action', '')
        prompt_parts.append(f"- {issue_type}: {field} - {action}")
    
    prompt_parts.extend([
        "",
        "For each issue, follow the suggested action. Update the metadata comprehensively."
    ])
    
    return "\n".join(prompt_parts)


def call_cursor_agent(workspace: str, prompt: str) -> tuple[bool, Optional[str]]:
    """Call cursor-agent and return success status and output."""
    try:
        # Ensure workspace is an absolute path
        workspace_abs = os.path.abspath(workspace)
        
        # Pass prompt as command-line argument (matching shell script behavior)
        result = subprocess.run(
            [
                "cursor-agent",
                "--print",
                "--workspace", workspace_abs,
                "--output-format", "text",
                prompt
            ],
            text=True,
            capture_output=True,
            timeout=300  # 5 minute timeout per record
        )
        
        # Log detailed information for debugging
        stdout_content = result.stdout.strip() if result.stdout else ""
        stderr_content = result.stderr.strip() if result.stderr else ""
        
        # Combine stdout and stderr for comprehensive error reporting
        # (cursor-agent may write to either stream)
        combined_output = ""
        if stdout_content:
            combined_output += stdout_content
        if stderr_content:
            if combined_output:
                combined_output += "\n--- stderr ---\n" + stderr_content
            else:
                combined_output = stderr_content
        
        if result.returncode != 0:
            # Build comprehensive error message
            error_parts = []
            if combined_output:
                error_parts.append(f"output: {combined_output}")
            else:
                error_parts.append("No output")
            error_parts.append(f"return code: {result.returncode}")
            error_msg = " | ".join(error_parts)
            logger.debug(f"cursor-agent failed: {error_msg}")
            return False, error_msg
        
        # Success case - return combined output (cursor-agent might write to stderr even on success)
        return True, combined_output if combined_output else stdout_content
    except subprocess.TimeoutExpired:
        return False, "Timeout after 5 minutes"
    except FileNotFoundError:
        return False, "cursor-agent not found in PATH"
    except Exception as e:
        return False, f"Exception calling cursor-agent: {str(e)}"


@dataclass
class RecordStats:
    """Statistics for a single record processing."""
    record_id: str
    file_path: str
    issues_count: int
    changed: bool = False
    error: Optional[str] = None
    changes_detail: Optional[Dict[str, List[Dict[str, Any]]]] = None


@dataclass
class SummaryStats:
    """Summary statistics for all processed records."""
    total: int = 0
    updated: int = 0
    no_change: int = 0
    failed: int = 0
    records: List[RecordStats] = field(default_factory=list)
    total_fields_added: int = 0
    total_fields_modified: int = 0
    total_fields_removed: int = 0


def process_record(record: Dict[str, Any], stats: SummaryStats, current_index: int, base_dir: str) -> RecordStats:
    """Process a single record with change detection."""
    record_id = record.get('record_id', 'unknown')
    file_path_str = record.get('file_path', '')
    issues = record.get('issues', [])
    issues_count = len(issues)
    
    full_file_path = os.path.join(base_dir, "data", "entities", file_path_str)
    relative_file_path = f"data/entities/{file_path_str}"
    
    record_stats = RecordStats(
        record_id=record_id,
        file_path=file_path_str,
        issues_count=issues_count
    )
    
    logger.info(f"[{current_index + 1}/{stats.total}] Processing: {file_path_str}")
    logger.info(f"  Record ID: {record_id}")
    logger.info(f"  Issues to fix: {issues_count}")
    
    # Check if file exists
    if not os.path.exists(full_file_path):
        error_msg = f"File not found: {full_file_path}"
        logger.error(f"  ✗ {error_msg}")
        record_stats.error = error_msg
        stats.failed += 1
        return record_stats
    
    # Load YAML before processing
    try:
        with open(full_file_path, 'r', encoding='utf-8') as f:
            before_yaml = yaml.load(f, Loader=Loader)
    except Exception as e:
        error_msg = f"Error loading YAML before processing: {e}"
        logger.error(f"  ✗ {error_msg}")
        record_stats.error = error_msg
        stats.failed += 1
        return record_stats
    
    # Calculate hash before processing
    before_hash = calculate_file_hash(full_file_path)
    
    # Build prompt
    prompt = build_prompt(record)
    
    # Call cursor-agent
    success, output = call_cursor_agent(base_dir, prompt)
    
    if not success:
        error_msg = output or "Unknown error"
        logger.error(f"  ✗ Failed to process {record_id}")
        logger.error(f"  Error details: {error_msg}")
        record_stats.error = error_msg
        stats.failed += 1
        return record_stats
    
    # Log successful cursor-agent call (even if no file changes detected)
    if output:
        logger.debug(f"  cursor-agent output: {output[:200]}...")
    
    # Calculate hash after processing
    after_hash = calculate_file_hash(full_file_path)
    
    # Check if file was modified
    if before_hash and after_hash and before_hash != after_hash:
        logger.info(f"  ✓ Updated {record_id}")
        logger.info(f"  File modified: {file_path_str}")
        record_stats.changed = True
        stats.updated += 1
        
        # Load YAML after processing and detect changes
        try:
            with open(full_file_path, 'r', encoding='utf-8') as f:
                after_yaml = yaml.load(f, Loader=Loader)
            
            # Detect detailed changes
            changes = detect_yaml_changes(before_yaml, after_yaml)
            record_stats.changes_detail = changes
            
            # Log detailed changes
            added_count = len(changes.get("added", []))
            modified_count = len(changes.get("modified", []))
            removed_count = len(changes.get("removed", []))
            
            logger.info(f"  Changes detected:")
            logger.info(f"    - Added: {added_count} field(s)")
            logger.info(f"    - Modified: {modified_count} field(s)")
            logger.info(f"    - Removed: {removed_count} field(s)")
            
            # Log specific changes (limit to first 10 of each type for readability)
            if changes.get("added"):
                logger.info(f"  Added fields:")
                for change in changes["added"][:10]:
                    logger.info(f"    + {change['path']}: {str(change['value'])[:100]}")
                if len(changes["added"]) > 10:
                    logger.info(f"    ... and {len(changes['added']) - 10} more")
            
            if changes.get("modified"):
                logger.info(f"  Modified fields:")
                for change in changes["modified"][:10]:
                    old_val = str(change['old_value'])[:80]
                    new_val = str(change['new_value'])[:80]
                    logger.info(f"    ~ {change['path']}:")
                    logger.info(f"      Old: {old_val}")
                    logger.info(f"      New: {new_val}")
                if len(changes["modified"]) > 10:
                    logger.info(f"    ... and {len(changes['modified']) - 10} more")
            
            if changes.get("removed"):
                logger.info(f"  Removed fields:")
                for change in changes["removed"][:10]:
                    logger.info(f"    - {change['path']}: {str(change['value'])[:100]}")
                if len(changes["removed"]) > 10:
                    logger.info(f"    ... and {len(changes['removed']) - 10} more")
            
            # Update summary statistics
            stats.total_fields_added += added_count
            stats.total_fields_modified += modified_count
            stats.total_fields_removed += removed_count
            
        except Exception as e:
            logger.warning(f"  Warning: Could not detect detailed changes: {e}")
    else:
        logger.info(f"  ○ No changes detected for {record_id}")
        logger.info(f"  File unchanged: {file_path_str}")
        stats.no_change += 1
    
    return record_stats


def detect_yaml_changes(before_dict: Dict[str, Any], after_dict: Dict[str, Any], path: str = "") -> Dict[str, List[Dict[str, Any]]]:
    """
    Recursively compare two YAML dictionaries and detect changes.
    
    Returns a dictionary with:
    - "added": list of fields added (present in after, not in before)
    - "modified": list of fields modified (present in both but different)
    - "removed": list of fields removed (present in before, not in after)
    """
    changes = {
        "added": [],
        "modified": [],
        "removed": []
    }
    
    def _normalize_value(value):
        """Normalize value for comparison (handle lists, dicts, etc.)"""
        if isinstance(value, list):
            return tuple(sorted(_normalize_value(v) for v in value) if all(isinstance(v, (str, int, float, bool)) for v in value) else value)
        elif isinstance(value, dict):
            return tuple(sorted((k, _normalize_value(v)) for k, v in value.items()))
        return value
    
    def _compare_dicts(before: Dict, after: Dict, current_path: str):
        """Recursively compare dictionaries"""
        # Get all keys from both dicts
        all_keys = set(before.keys()) | set(after.keys())
        
        for key in all_keys:
            field_path = f"{current_path}.{key}" if current_path else key
            
            if key not in before:
                # Field was added
                changes["added"].append({
                    "path": field_path,
                    "value": after[key]
                })
            elif key not in after:
                # Field was removed
                changes["removed"].append({
                    "path": field_path,
                    "value": before[key]
                })
            else:
                before_val = before[key]
                after_val = after[key]
                
                # If both are dicts, recurse
                if isinstance(before_val, dict) and isinstance(after_val, dict):
                    _compare_dicts(before_val, after_val, field_path)
                # If both are lists, compare elements
                elif isinstance(before_val, list) and isinstance(after_val, list):
                    # Simple comparison - if lists are different, mark as modified
                    if _normalize_value(before_val) != _normalize_value(after_val):
                        changes["modified"].append({
                            "path": field_path,
                            "old_value": before_val,
                            "new_value": after_val
                        })
                # Otherwise, direct comparison
                else:
                    if before_val != after_val:
                        changes["modified"].append({
                            "path": field_path,
                            "old_value": before_val,
                            "new_value": after_val
                        })
    
    _compare_dicts(before_dict, after_dict, path)
    return changes


def generate_full_report(issues, records_with_issues, total_records, output_path):
    """Generate the full comprehensive report."""
    report_lines = []
    report_lines.append("DATA QUALITY ANALYSIS REPORT")
    report_lines.append("=" * 80)
    report_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report_lines.append(f"Total Records Analyzed: {total_records}")
    report_lines.append(f"Total Issues Found: {len(issues)}")
    report_lines.append(f"Records with Issues: {len(records_with_issues)}")
    report_lines.append("")
    
    # Group issues by type
    issues_by_type = {}
    for issue in issues:
        issue_type = issue["issue_type"]
        if issue_type not in issues_by_type:
            issues_by_type[issue_type] = []
        issues_by_type[issue_type].append(issue)
    
    # Report issues by type
    report_lines.append("=== ISSUES BY TYPE ===")
    report_lines.append("")
    
    for issue_type in sorted(issues_by_type.keys()):
        issues_list = issues_by_type[issue_type]
        report_lines.append(f"[{issue_type}]")
        report_lines.append(f"Count: {len(issues_list)}")
        report_lines.append(f"Priority: {issues_list[0].get('priority', 'MEDIUM')}")
        report_lines.append("")
        
        for issue in issues_list[:50]:  # Limit to first 50 per type for readability
            report_lines.append(f"File: {issue['file_path']}")
            report_lines.append(f"Record ID: {issue['record_id']}")
            report_lines.append(f"Country: {issue.get('country_code', 'UNKNOWN')}")
            report_lines.append(f"Issue: {issue_type}")
            report_lines.append(f"Field: {issue['field']}")
            report_lines.append(f"Current Value: {issue['current_value']}")
            report_lines.append(f"Suggested Action: {issue['suggested_action']}")
            report_lines.append("")
        
        if len(issues_list) > 50:
            n = len(issues_list) - 50
            report_lines.append(f"... and {n} more record" + ("s" if n != 1 else "") + " with this issue")
            report_lines.append("")
    
    # Summary by issue type
    report_lines.append("")
    report_lines.append("=== SUMMARY BY ISSUE TYPE ===")
    report_lines.append("")
    for issue_type in sorted(issues_by_type.keys()):
        count = len(issues_by_type[issue_type])
        priority = issues_by_type[issue_type][0].get("priority", "MEDIUM") if issues_by_type[issue_type] else "MEDIUM"
        report_lines.append(f"{issue_type} ({priority}): {count} issue" + ("s" if count != 1 else ""))
    
    # Summary by priority
    report_lines.append("")
    report_lines.append("=== SUMMARY BY PRIORITY ===")
    report_lines.append("")
    issues_by_priority = {}
    for issue in issues:
        priority = issue.get("priority", "MEDIUM")
        if priority not in issues_by_priority:
            issues_by_priority[priority] = []
        issues_by_priority[priority].append(issue)
    
    for priority in ["CRITICAL", "IMPORTANT", "MEDIUM", "LOW"]:
        if priority in issues_by_priority:
            count = len(issues_by_priority[priority])
            report_lines.append(f"{priority}: {count} issue" + ("s" if count != 1 else ""))
    
    # Records with multiple issues
    report_lines.append("")
    report_lines.append("=== RECORDS WITH MULTIPLE ISSUES (3+) ===")
    report_lines.append("")
    
    multi_issue_records = {
        rid: data for rid, data in records_with_issues.items() if len(data["issues"]) >= 3
    }
    
    if multi_issue_records:
        for record_id, data in sorted(multi_issue_records.items(), key=lambda x: len(x[1]["issues"]), reverse=True)[:100]:
            report_lines.append(f"Record ID: {record_id}")
            report_lines.append(f"File: {data['file_path']}")
            report_lines.append(f"Country: {data.get('country_code', 'UNKNOWN')}")
            report_lines.append(f"Issue Count: {len(data['issues'])}")
            report_lines.append("Issues:")
            for issue in data["issues"]:
                report_lines.append(f"  - {issue['issue_type']} ({issue.get('priority', 'MEDIUM')}): {issue['field']}")
            report_lines.append("")
    else:
        report_lines.append("No records found with 3+ issues")
    
    # Write report to file
    report_content = "\n".join(report_lines)
    with open(output_path, "w", encoding="utf8") as f:
        f.write(report_content)


def generate_country_reports(issues_by_country, records_by_country, output_dir):
    """Generate reports for each country."""
    countries_dir = os.path.join(output_dir, "countries")
    os.makedirs(countries_dir, exist_ok=True)

    # Remove stale reports for countries that no longer have issues
    countries_with_issues = {c for c, issues in issues_by_country.items() if issues}
    if os.path.exists(countries_dir):
        for f in os.listdir(countries_dir):
            if f.endswith(".txt"):
                country_code = f[:-4]
                if country_code not in countries_with_issues:
                    stale_file = os.path.join(countries_dir, f)
                    os.remove(stale_file)

    for country_code, country_issues in issues_by_country.items():
        if not country_issues:
            continue
        
        country_records = records_by_country.get(country_code, {})
        
        report_lines = []
        report_lines.append(f"DATA QUALITY REPORT - COUNTRY: {country_code}")
        report_lines.append("=" * 80)
        report_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"Country Code: {country_code}")
        report_lines.append(f"Total Records with Issues: {len(country_records)}")
        report_lines.append(f"Total Issues Found: {len(country_issues)}")
        report_lines.append("")
        
        # Group issues by type
        issues_by_type = {}
        for issue in country_issues:
            issue_type = issue["issue_type"]
            if issue_type not in issues_by_type:
                issues_by_type[issue_type] = []
            issues_by_type[issue_type].append(issue)
        
        # Report issues by type
        report_lines.append("=== ISSUES BY TYPE ===")
        report_lines.append("")
        
        for issue_type in sorted(issues_by_type.keys()):
            issues_list = issues_by_type[issue_type]
            report_lines.append(f"[{issue_type}]")
            report_lines.append(f"Count: {len(issues_list)}")
            report_lines.append(f"Priority: {issues_list[0].get('priority', 'MEDIUM')}")
            report_lines.append("")
            
            for issue in issues_list[:100]:  # Show more for country-specific reports
                report_lines.append(f"File: {issue['file_path']}")
                report_lines.append(f"Record ID: {issue['record_id']}")
                report_lines.append(f"Issue: {issue_type}")
                report_lines.append(f"Field: {issue['field']}")
                report_lines.append(f"Current Value: {issue['current_value']}")
                report_lines.append(f"Suggested Action: {issue['suggested_action']}")
                report_lines.append("")
            
            if len(issues_list) > 100:
                n = len(issues_list) - 100
                report_lines.append(f"... and {n} more record" + ("s" if n != 1 else "") + " with this issue")
                report_lines.append("")
        
        # Summary by issue type
        report_lines.append("")
        report_lines.append("=== SUMMARY BY ISSUE TYPE ===")
        report_lines.append("")
        for issue_type in sorted(issues_by_type.keys()):
            count = len(issues_by_type[issue_type])
            report_lines.append(f"{issue_type}: {count} issue" + ("s" if count != 1 else ""))
        
        # Records with multiple issues
        multi_issue_records = {
            rid: data for rid, data in country_records.items() if len(data["issues"]) >= 3
        }
        
        if multi_issue_records:
            report_lines.append("")
            report_lines.append("=== RECORDS WITH MULTIPLE ISSUES (3+) ===")
            report_lines.append("")
            for record_id, data in sorted(multi_issue_records.items(), key=lambda x: len(x[1]["issues"]), reverse=True)[:50]:
                report_lines.append(f"Record ID: {record_id}")
                report_lines.append(f"File: {data['file_path']}")
                report_lines.append(f"Issue Count: {len(data['issues'])}")
                report_lines.append("Issues:")
                for issue in data["issues"]:
                    report_lines.append(f"  - {issue['issue_type']}: {issue['field']}")
                report_lines.append("")
        
        # Write country report
        country_file = os.path.join(countries_dir, f"{country_code}.txt")
        report_content = "\n".join(report_lines)
        with open(country_file, "w", encoding="utf8") as f:
            f.write(report_content)


def generate_priority_reports(issues_by_priority, output_dir):
    """Generate reports for each priority level."""
    priorities_dir = os.path.join(output_dir, "priorities")
    os.makedirs(priorities_dir, exist_ok=True)
    
    for priority in ["CRITICAL", "IMPORTANT", "MEDIUM", "LOW"]:
        priority_issues = issues_by_priority.get(priority, [])
        report_lines = []
        if not priority_issues:
            report_lines.append(f"DATA QUALITY REPORT - PRIORITY: {priority}")
            report_lines.append("=" * 80)
            report_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            report_lines.append(f"Priority Level: {priority}")
            report_lines.append(f"Total Issues Found: 0")
            report_lines.append("")
            report_lines.append("No issues at this priority level.")
            priority_file = os.path.join(priorities_dir, f"{priority}.txt")
            with open(priority_file, "w", encoding="utf8") as f:
                f.write("\n".join(report_lines))
            continue

        report_lines = []
        report_lines.append(f"DATA QUALITY REPORT - PRIORITY: {priority}")
        report_lines.append("=" * 80)
        report_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"Priority Level: {priority}")
        report_lines.append(f"Total Issues Found: {len(priority_issues)}")
        report_lines.append("")
        
        # Group issues by type
        issues_by_type = {}
        for issue in priority_issues:
            issue_type = issue["issue_type"]
            if issue_type not in issues_by_type:
                issues_by_type[issue_type] = []
            issues_by_type[issue_type].append(issue)
        
        # Report issues by type
        report_lines.append("=== ISSUES BY TYPE ===")
        report_lines.append("")
        
        for issue_type in sorted(issues_by_type.keys()):
            issues_list = issues_by_type[issue_type]
            report_lines.append(f"[{issue_type}]")
            report_lines.append(f"Count: {len(issues_list)}")
            report_lines.append("")
            
            for issue in issues_list[:100]:
                report_lines.append(f"File: {issue['file_path']}")
                report_lines.append(f"Record ID: {issue['record_id']}")
                report_lines.append(f"Country: {issue.get('country_code', 'UNKNOWN')}")
                report_lines.append(f"Issue: {issue_type}")
                report_lines.append(f"Field: {issue['field']}")
                report_lines.append(f"Current Value: {issue['current_value']}")
                report_lines.append(f"Suggested Action: {issue['suggested_action']}")
                report_lines.append("")
            
            if len(issues_list) > 100:
                n = len(issues_list) - 100
                report_lines.append(f"... and {n} more record" + ("s" if n != 1 else "") + " with this issue")
                report_lines.append("")
        
        # Summary by issue type
        report_lines.append("")
        report_lines.append("=== SUMMARY BY ISSUE TYPE ===")
        report_lines.append("")
        for issue_type in sorted(issues_by_type.keys()):
            count = len(issues_by_type[issue_type])
            report_lines.append(f"{issue_type}: {count} issue" + ("s" if count != 1 else ""))
        
        # Summary by country
        report_lines.append("")
        report_lines.append("=== SUMMARY BY COUNTRY ===")
        report_lines.append("")
        issues_by_country = {}
        for issue in priority_issues:
            country_code = issue.get("country_code", "UNKNOWN")
            if country_code not in issues_by_country:
                issues_by_country[country_code] = []
            issues_by_country[country_code].append(issue)
        
        for country_code in sorted(issues_by_country.keys()):
            count = len(issues_by_country[country_code])
            report_lines.append(f"{country_code}: {count} issue" + ("s" if count != 1 else ""))
        
        # Write priority report
        priority_file = os.path.join(priorities_dir, f"{priority}.txt")
        report_content = "\n".join(report_lines)
        with open(priority_file, "w", encoding="utf8") as f:
            f.write(report_content)


RULE_DESCRIPTIONS = {
    "OWNER_LOCATION_SUBREGION_REQUIRED": (
        "Verifies: (1) Regional/Local government owners have owner.location.level=30 and "
        "owner.location.subregion with id and name; (2) When owner has subregion, the file must be "
        "in the matching subregion directory (not Federal); (3) When file is in a subregion "
        "directory (e.g. US-TX/), owner.location.subregion must match that directory."
    ),
    "OWNER_SUBREGION_FEDERAL_DIRECTORY_MISMATCH": (
        "Verifies that when a record has owner.location.subregion, the file is stored in the "
        "matching subregion directory (e.g. US-CA/), not in Federal/."
    ),
    "SUBREGION_UNK_PLACEHOLDER": (
        "Identifies records with subregion '<country_code>-UNK' (e.g. ES-UNK, NL-UNK). "
        "UNK is a placeholder for unknown subregion, not a real ISO3166-2 code. "
        "These records should be reviewed and fixed by inferring the real subregion or moving to Federal/."
    ),
    "DUPLICATE_LINK": (
        "Identifies records that share the same portal link. Multiple catalog entries pointing to "
        "the same URL may be duplicates; review and deduplicate or clarify distinct roles."
    ),
    "DUPLICATE_LINK_NORMALIZED": (
        "Identifies records that become duplicates after URL canonicalization "
        "(scheme/host normalization, default ports, trailing slash handling). "
        "Reports include a preferred keeper (https, non-www, non-Unknown path)."
    ),
    "DUPLICATE_IDENTIFIER_URL_NORMALIZED": (
        "Identifies records whose identifiers[].url values canonicalize to the same URL "
        "after scheme/host/trailing-slash normalization."
    ),
    "DUPLICATE_RECORD_ID": (
        "Identifies the same catalog id appearing in more than one YAML file path. "
        "IDs must be unique across the registry; merge or rename one of the records."
    ),
    "INVALID_CATALOG_EXPORT_URL": (
        "catalog_export must be a valid URL format (scheme + netloc) when present."
    ),
    "INVALID_OWNER_TYPE": (
        "owner.type must be a canonical value from data/reference/owner_types.yaml."
    ),
    "IS_NATIONAL_AGENCY_OR_TOPIC": (
        "properties.is_national is true on a catalog that is not the country's "
        "official catalog of that type. Keep the flag only for the national "
        "open-data portal, NSDI/national geoportal/INSPIRE node, or NSO "
        "statistical product. Agency, thematic, scientific, and subnational "
        "catalogs must use is_national: false even when the owner is a "
        "central/federal body. Do not bulk-set the flag from a Federal/ path "
        "or a .gov/.mil hostname."
    ),
    "OWNER_TYPE_NONCANONICAL": (
        "owner.type matches a known synonym; replace with the canonical value "
        "(e.g. University → Academy)."
    ),
    "PATH_COUNTRY_MISMATCH": (
        "File path country directory must match owner/coverage country metadata, "
        "except allowlisted roots (EU, World, International, Unknown, ...)."
    ),
    "MISSING_ENDPOINTS": (
        "Records with api=true must list at least one endpoint (integrity/coherence)."
    ),
    "RIGHTS_INCOMPLETE": (
        "Identifies records whose rights object has only one of license_id, license_name, or "
        "license_url. Add at least two of these fields so license information is complete and unambiguous."
    ),
    "INVALID_ACCESS_MODE": (
        "access_mode values must be one of: open, restricted, limited, public, protected, closed, private."
    ),
    "INVALID_CATALOG_TYPE": (
        "catalog_type must match one of the schema-allowed values (e.g. Open data portal, Geoportal, etc.)."
    ),
    "INVALID_STATUS": (
        "status must be one of: active, inactive, uncertain, scheduled, deprecated."
    ),
    "INVALID_API_STATUS": (
        "api_status must be one of: active, inactive, uncertain."
    ),
    "TRUST_SCORE_OUT_OF_BOUNDS": (
        "trust_score must be a number between 0 and 100 when present."
    ),
    "INVALID_IDENTIFIER_URL": (
        "identifiers[].url must be a valid URL format (scheme + netloc) when present."
    ),
    "INVALID_RIGHTS_URL": (
        "rights.tos_url, privacy_policy_url, and license_url must be valid URL format when present."
    ),
    "CATALOG_TYPE_DIRECTORY_MISMATCH": (
        "File path subdirectory must match catalog_type (e.g. geo/ for Geoportal, opendata/ for Open data portal)."
    ),
    "INVALID_NESTED_TYPE": (
        "Nested catalog fields must use a single Python type so DuckDB/Parquet can infer "
        "STRUCT and LIST columns. Country/macroregion/subregion/software ids, tags, langs, "
        "and topics leaves are strings; coverage level and dataset_count_reported are integers; "
        "api and properties flags are booleans. Quote YAML 1.1 boolean-looking codes "
        "(NO for Norway) and numeric M49 / tag values (id: '155', '911')."
    ),
    "INVALID_COUNTRY_CODE": (
        "owner.location.country.id and coverage[].location.country.id must use valid ISO 3166-1 country codes."
    ),
    "COUNTRY_NAME_ID_MISMATCH": (
        "When country has both id and name, the name must match the canonical name for that country code "
        "(e.g. id=US, name=United States)."
    ),
    "SUBREGION_NAME_ID_MISMATCH": (
        "When subregion has both id and name, the name must match the canonical subdivision name for that "
        "ISO 3166-2 code (e.g. id=US-CA, name=California)."
    ),
    "TOPIC_SCHEMA_VIOLATION": (
        "Topics must be objects with type, id, and/or name fields, not bare strings."
    ),
}

def generate_rule_reports(issues_by_type, output_dir):
    """Generate reports for each issue type (rule)."""
    rules_dir = os.path.join(output_dir, "rules")
    os.makedirs(rules_dir, exist_ok=True)

    for issue_type in sorted(issues_by_type.keys()):
        issues_list = issues_by_type[issue_type]
        if not issues_list:
            continue

        priority = issues_list[0].get("priority", "MEDIUM")
        report_lines = []
        report_lines.append(f"DATA QUALITY REPORT - RULE: {issue_type}")
        report_lines.append("=" * 80)
        report_lines.append(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"Issue Type: {issue_type}")
        report_lines.append(f"Priority: {priority}")
        report_lines.append(f"Total Issues Found: {len(issues_list)}")
        rule_desc = RULE_DESCRIPTIONS.get(issue_type)
        if not rule_desc and issue_type.startswith("SOFTWARE_EXPECTED_ENDPOINTS_MISSING_"):
            software_suffix = issue_type.replace("SOFTWARE_EXPECTED_ENDPOINTS_MISSING_", "").lower()
            rule_desc = (
                f"Identifies records using software.id='{software_suffix}' (API-capable per software definitions) "
                "that have no endpoints listed. Add at least one API endpoint for discovery and integration."
            )
        if rule_desc:
            report_lines.append("")
            report_lines.append(f"Rule: {rule_desc}")
        report_lines.append("")

        # Summary by country
        issues_by_country = {}
        for issue in issues_list:
            country = issue.get("country_code", "UNKNOWN")
            issues_by_country[country] = issues_by_country.get(country, 0) + 1

        report_lines.append("=== SUMMARY BY COUNTRY ===")
        report_lines.append("")
        for country_code in sorted(issues_by_country.keys()):
            c = issues_by_country[country_code]
            report_lines.append(f"{country_code}: {c} issue" + ("s" if c != 1 else ""))
        report_lines.append("")

        # Summary by record
        issues_by_record = {}
        for issue in issues_list:
            rid = issue.get("record_id", "unknown")
            issues_by_record[rid] = issues_by_record.get(rid, 0) + 1

        report_lines.append("=== SUMMARY BY RECORD ===")
        report_lines.append("")
        for rid, count in sorted(issues_by_record.items(), key=lambda x: x[1], reverse=True):
            report_lines.append(f"{rid}: {count} issue" + ("s" if count != 1 else ""))
        report_lines.append("")

        # List all issues (no limit)
        report_lines.append("=== ISSUES ===")
        report_lines.append("")
        for issue in issues_list:
            report_lines.append(f"File: {issue['file_path']}")
            report_lines.append(f"Record ID: {issue['record_id']}")
            report_lines.append(f"Country: {issue.get('country_code', 'UNKNOWN')}")
            report_lines.append(f"Issue: {issue_type}")
            report_lines.append(f"Field: {issue['field']}")
            current_val = issue["current_value"]
            if isinstance(current_val, dict):
                current_val_str = json.dumps(current_val, ensure_ascii=False)
            else:
                current_val_str = str(current_val) if current_val is not None else ""
            report_lines.append(f"Current Value: {current_val_str}")
            report_lines.append(f"Suggested Action: {issue['suggested_action']}")
            report_lines.append("")

        # Write rule report with sanitized filename
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", issue_type)
        rule_file = os.path.join(rules_dir, f"{safe_name}.txt")
        report_content = "\n".join(report_lines)
        with open(rule_file, "w", encoding="utf8") as f:
            f.write(report_content)

    # Remove stale rule reports for issue types that now have 0 issues
    known_issue_types = (
        ISSUE_PRIORITY_MAP.get("CRITICAL", [])
        + ISSUE_PRIORITY_MAP.get("IMPORTANT", [])
        + ISSUE_PRIORITY_MAP.get("MEDIUM", [])
        + ISSUE_PRIORITY_MAP.get("LOW", [])
    )
    for issue_type in known_issue_types:
        if issues_by_type.get(issue_type):
            continue
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", issue_type)
        rule_file = os.path.join(rules_dir, f"{safe_name}.txt")
        if os.path.exists(rule_file):
            os.remove(rule_file)

    # Remove legacy SOFTWARE_EXPECTED_ENDPOINTS_MISSING.txt (replaced by per-software rules)
    legacy_rule = os.path.join(rules_dir, "SOFTWARE_EXPECTED_ENDPOINTS_MISSING.txt")
    if os.path.exists(legacy_rule):
        os.remove(legacy_rule)

    # Remove stale SOFTWARE_EXPECTED_ENDPOINTS_MISSING_* rule files with 0 issues
    for rule_path in glob.glob(os.path.join(rules_dir, "SOFTWARE_EXPECTED_ENDPOINTS_MISSING_*.txt")):
        stem = os.path.basename(rule_path)[:-4]  # strip .txt
        if not issues_by_type.get(stem):
            os.remove(rule_path)


_LANG_NAMES_CACHE = None
_CONTENT_TYPES_CACHE = None


def get_lang_names():
    """Map ISO 639-1 style codes to English names from data/reference/langs.csv."""
    global _LANG_NAMES_CACHE
    if _LANG_NAMES_CACHE is not None:
        return _LANG_NAMES_CACHE
    path = os.path.join(_REPO_ROOT, "data", "reference", "langs.csv")
    names = {}
    with open(path, "r", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            code = (row.get("code") or "").strip().upper()
            name = (row.get("name") or "").strip()
            if code and name:
                names[code] = name
    _LANG_NAMES_CACHE = names
    return names


def get_canonical_content_types():
    """Load canonical content_types from data/reference/content_types.yaml."""
    global _CONTENT_TYPES_CACHE
    if _CONTENT_TYPES_CACHE is not None:
        return _CONTENT_TYPES_CACHE
    path = os.path.join(_REPO_ROOT, "data", "reference", "content_types.yaml")
    with open(path, "r", encoding="utf-8") as handle:
        loaded = yaml.load(handle, Loader=Loader)
    if not isinstance(loaded, list):
        raise ValueError(f"Expected a list in {path}")
    _CONTENT_TYPES_CACHE = frozenset(
        item.strip() for item in loaded if isinstance(item, str) and item.strip()
    )
    return _CONTENT_TYPES_CACHE


def _coverage_country_ids(record):
    """Return coverage country ids in order, skipping empty values."""
    ids = []
    for entry in record.get("coverage") or []:
        if not isinstance(entry, dict):
            continue
        location = entry.get("location") or {}
        country = location.get("country") or {}
        if isinstance(country, dict):
            country_id = country.get("id")
            if isinstance(country_id, str) and country_id.strip():
                ids.append(country_id.strip())
    return ids


def _is_non_sovereign_country(country_id):
    if not isinstance(country_id, str):
        return True
    return country_id.strip().upper() in PATH_COUNTRY_ALLOWLIST


def check_coverage_level_values(record):
    """Flag coverage levels outside the geographic-level vocabulary."""
    issues = []
    for idx, entry in enumerate(record.get("coverage") or []):
        if not isinstance(entry, dict):
            continue
        location = entry.get("location") or {}
        if "level" not in location or location.get("level") is None:
            continue
        level = location.get("level")
        try:
            level_int = int(level)
        except (TypeError, ValueError):
            level_int = None
        if level_int in COVERAGE_LEVELS_ALLOWED:
            continue
        issues.append(
            {
                "issue_type": "COVERAGE_LEVEL_NONSTANDARD",
                "field": f"coverage[{idx}].location.level",
                "current_value": level,
                "suggested_action": (
                    "Set coverage level to 10 (supranational), 20 (national), "
                    "30 (first-level subnational), 40, 50, or 60."
                ),
            }
        )
    return issues if issues else None


def check_owner_level_missing(record):
    """Central and federal owners need owner.location.level.

    Regional and local owners are already covered by
    OWNER_LOCATION_SUBREGION_REQUIRED.
    """
    owner = record.get("owner") or {}
    owner_type = owner.get("type")
    if owner_type not in CENTRAL_OWNER_TYPES:
        return None
    location = owner.get("location") or {}
    if not isinstance(location, dict):
        return None
    if location.get("level") is not None:
        return None
    return {
        "issue_type": "OWNER_LEVEL_MISSING",
        "field": "owner.location.level",
        "current_value": {"owner_type": owner_type, "level": None},
        "suggested_action": (
            "Set owner.location.level to 20 for a national government owner, "
            "or 10 when the owner is supranational."
        ),
    }


def check_gov_coverage_country_mismatch(record):
    """Government owner country must match a single sovereign coverage country."""
    owner = record.get("owner") or {}
    if owner.get("type") not in GOVERNMENT_OWNER_TYPES:
        return None
    location = owner.get("location") or {}
    country = location.get("country") or {}
    owner_country = country.get("id") if isinstance(country, dict) else None
    if not isinstance(owner_country, str) or not owner_country.strip():
        return None
    owner_country = owner_country.strip()
    coverage_ids = list(dict.fromkeys(_coverage_country_ids(record)))
    if len(coverage_ids) != 1:
        return None
    coverage_country = coverage_ids[0]
    if _is_non_sovereign_country(coverage_country) or _is_non_sovereign_country(owner_country):
        return None
    if coverage_country == owner_country:
        return None
    return {
        "issue_type": "GOV_COVERAGE_COUNTRY_MISMATCH",
        "field": "coverage",
        "current_value": {
            "owner_country": owner_country,
            "coverage_country": coverage_country,
            "owner_type": owner.get("type"),
        },
        "suggested_action": (
            "Government owner country and the single coverage country differ. "
            "Align them, or record genuine multi-country coverage as separate "
            "coverage entries."
        ),
    }


def check_endpoint_type_aliases(record):
    """Flag retired endpoint type names."""
    issues = []
    for idx, endpoint in enumerate(record.get("endpoints") or []):
        if not isinstance(endpoint, dict):
            continue
        endpoint_type = endpoint.get("type")
        if endpoint_type not in ENDPOINT_TYPE_ALIASES:
            continue
        replacement = ENDPOINT_TYPE_ALIASES[endpoint_type]
        if replacement:
            action = (
                f"Replace endpoint type '{endpoint_type}' with '{replacement}'."
            )
        else:
            action = (
                f"Replace endpoint type '{endpoint_type}' with a specific type "
                "already used for this software (see docs/vocabularies.md)."
            )
        issues.append(
            {
                "issue_type": "ENDPOINT_TYPE_ALIAS",
                "field": f"endpoints[{idx}].type",
                "current_value": endpoint_type,
                "suggested_action": action,
            }
        )
    return issues if issues else None


def check_topic_type_values(record):
    """Flag topic types outside EU data themes and ISO 19115."""
    issues = []
    for idx, topic in enumerate(record.get("topics") or []):
        if not isinstance(topic, dict):
            continue
        topic_type = topic.get("type")
        if not isinstance(topic_type, str) or not topic_type.strip():
            continue
        if topic_type in CANONICAL_TOPIC_TYPES:
            continue
        issues.append(
            {
                "issue_type": "TOPIC_TYPE_NONCANONICAL",
                "field": f"topics[{idx}].type",
                "current_value": topic_type,
                "suggested_action": (
                    "Use topic type 'eudatatheme' or 'iso19115'."
                ),
            }
        )
    return issues if issues else None


def check_language_reference(record):
    """Flag language codes and names that do not match langs.csv."""
    issues = []
    lang_names = get_lang_names()
    for idx, lang in enumerate(record.get("langs") or []):
        if not isinstance(lang, dict):
            continue
        code = lang.get("id")
        name = lang.get("name")
        if not isinstance(code, str) or not code.strip():
            continue
        code_key = code.strip().upper()
        expected = lang_names.get(code_key)
        if expected is None:
            issues.append(
                {
                    "issue_type": "LANGUAGE_CODE_UNKNOWN",
                    "field": f"langs[{idx}].id",
                    "current_value": code,
                    "suggested_action": (
                        "Use a language code from data/reference/langs.csv. "
                        "Chinese is ZH, not CN."
                    ),
                }
            )
            continue
        if isinstance(name, str) and name.strip() and name.strip().casefold() != expected.casefold():
            issues.append(
                {
                    "issue_type": "LANGUAGE_NAME_NONCANONICAL",
                    "field": f"langs[{idx}].name",
                    "current_value": {"id": code_key, "name": name, "expected": expected},
                    "suggested_action": (
                        f"Set langs name for {code_key} to '{expected}'."
                    ),
                }
            )
    return issues if issues else None


def check_access_mode_preferred(record):
    """Flag allowed access modes other than open and restricted."""
    issues = []
    access_mode = record.get("access_mode") or []
    if not isinstance(access_mode, list):
        return None
    for idx, value in enumerate(access_mode):
        if not isinstance(value, str):
            continue
        normalized = value.strip().lower()
        if normalized not in ACCESS_MODE_ALLOWED or normalized in ACCESS_MODE_PREFERRED:
            continue
        issues.append(
            {
                "issue_type": "ACCESS_MODE_NONPREFERRED",
                "field": f"access_mode[{idx}]",
                "current_value": value,
                "suggested_action": (
                    "Prefer access_mode 'open' or 'restricted'."
                ),
            }
        )
    return issues if issues else None


def check_content_type_values(record):
    """Flag content_types values outside the canonical list."""
    issues = []
    allowed = get_canonical_content_types()
    for idx, value in enumerate(record.get("content_types") or []):
        if not isinstance(value, str) or not value.strip():
            continue
        if value in allowed:
            continue
        issues.append(
            {
                "issue_type": "CONTENT_TYPE_NONCANONICAL",
                "field": f"content_types[{idx}]",
                "current_value": value,
                "suggested_action": (
                    "Use a value from data/reference/content_types.yaml "
                    "(dataset, map_layer, indicator, publication, microdata, document)."
                ),
            }
        )
    return issues if issues else None


def check_missing_rights_open_data(record):
    """Flag the official national open-data portal when it has no license fields.

    Agency and thematic catalogs stay unflagged even when the owner is central
    or federal government. ``properties.is_national`` marks the country's
    official catalog of this type.
    """
    properties = record.get("properties") or {}
    if not isinstance(properties, dict) or properties.get("is_national") is not True:
        return None
    if record.get("status") != "active":
        return None
    if record.get("catalog_type") != "Open data portal":
        return None
    access_mode = record.get("access_mode") or []
    if not isinstance(access_mode, list) or "open" not in access_mode:
        return None
    owner = record.get("owner") or {}
    if owner.get("type") not in CENTRAL_OWNER_TYPES:
        return None
    rights = record.get("rights") or {}
    if not isinstance(rights, dict):
        rights = {}
    if any(rights.get(key) for key in ("license_id", "license_name", "license_url")):
        return None
    return {
        "issue_type": "MISSING_RIGHTS",
        "field": "rights",
        "current_value": rights or None,
        "suggested_action": (
            "Add rights.license_id, license_name, and license_url for this "
            "official national open-data portal."
        ),
    }


def _corpus_issue(issue_type, field, current_value, suggested_action, meta):
    country_codes = meta.get("country_codes") or ["UNKNOWN"]
    return {
        "issue_type": issue_type,
        "field": field,
        "current_value": current_value,
        "suggested_action": suggested_action,
        "file_path": meta.get("file_path"),
        "record_id": meta.get("record_id"),
        "priority": get_priority_level(issue_type),
        "country_code": country_codes[0],
    }


def iter_is_national_excess_issues(records_metadata):
    """Yield issues when more than two catalogs of one type are national."""
    groups = defaultdict(list)
    for meta in records_metadata:
        if not meta.get("is_national"):
            continue
        owner_country = meta.get("owner_country")
        catalog_type = meta.get("catalog_type")
        if not owner_country or not catalog_type:
            continue
        groups[(owner_country, catalog_type)].append(meta)

    for (owner_country, catalog_type), metas in groups.items():
        if len(metas) <= IS_NATIONAL_MAX_PER_GROUP:
            continue
        sibling_ids = sorted(m.get("record_id") for m in metas)
        for meta in metas:
            yield (
                _corpus_issue(
                    "IS_NATIONAL_EXCESS",
                    "properties.is_national",
                    {
                        "owner_country": owner_country,
                        "catalog_type": catalog_type,
                        "national_count": len(metas),
                        "record_ids": sibling_ids,
                    },
                    (
                        f"{owner_country} has {len(metas)} {catalog_type} records "
                        "with is_national true. Keep at most one current catalog "
                        "and one legacy; set is_national false on the others."
                    ),
                    meta,
                ),
                meta,
            )


def iter_boilerplate_description_issues(records_metadata):
    """Yield one issue per catalog with a copied or template description."""
    groups = defaultdict(list)
    for meta in records_metadata:
        description = meta.get("description") or ""
        if not isinstance(description, str):
            continue
        description = description.strip()
        if len(description) > BOILERPLATE_DESCRIPTION_MIN_LENGTH:
            groups[description].append(meta)
    shared = {
        text
        for text, metas in groups.items()
        if len(metas) >= BOILERPLATE_DESCRIPTION_MIN_COPIES
    }

    for meta in records_metadata:
        description = meta.get("description") or ""
        if not isinstance(description, str):
            continue
        text = description.strip()
        lowered = text.casefold()
        phrase = next((item for item in BOILERPLATE_DESCRIPTION_PHRASES if item in lowered), None)
        is_shared = text in shared
        if not is_shared and phrase is None:
            continue
        reasons = []
        if is_shared:
            reasons.append(f"shared by {len(groups[text])} catalogs")
        if phrase is not None:
            reasons.append(f"contains '{phrase}'")
        yield (
            _corpus_issue(
                "BOILERPLATE_DESCRIPTION",
                "description",
                {
                    "reasons": reasons,
                    "shared_count": len(groups[text]) if is_shared else 1,
                    "excerpt": text[:120],
                },
                (
                    "Replace this description with text about this catalog. "
                    + "; ".join(reasons)
                    + "."
                ),
                meta,
            ),
            meta,
        )


@app.command()
def analyze_quality(output: str = None):
    """Analyze data portal records for missing values and data quality issues, generating organized reports"""
    typer.echo("Analyzing data quality in YAML files...")
    
    # Verify path exists
    if not os.path.exists(ROOT_DIR):
        typer.echo(f"Error: Entities directory not found at {ROOT_DIR}")
        raise typer.Exit(1)
    
    # Set up output directory
    if output is None:
        output_dir = os.path.join(_REPO_ROOT, "dataquality")
    else:
        output_dir = output
    
    # Create directory structure
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(os.path.join(output_dir, "countries"), exist_ok=True)
    os.makedirs(os.path.join(output_dir, "priorities"), exist_ok=True)
    os.makedirs(os.path.join(output_dir, "rules"), exist_ok=True)
    
    typer.echo(f"Scanning entities directory: {ROOT_DIR}")
    typer.echo(f"Output directory: {output_dir}")
    
    all_issues = []
    total_records = 0
    records_with_issues = {}
    records_metadata = []
    
    # Walk through all YAML files
    for root, dirs, files in tqdm.tqdm(os.walk(ROOT_DIR)):
        files = [os.path.join(root, fi) for fi in files if fi.endswith(".yaml")]
        for filename in files:
            total_records += 1
            try:
                f = open(filename, "r", encoding="utf8")
                record = yaml.load(f, Loader=Loader)
                f.close()
                
                if record is None:
                    continue
                
                record_id = record.get("id", "unknown")
                record_issues = []  # All issues with country-specific duplicates (for country reports)
                unique_record_issues = []  # Unique issues per record (for primary priority report)
                
                # Calculate relative path from ROOT_DIR for report
                rel_file_path = os.path.relpath(filename, ROOT_DIR)
                
                # Extract country codes from record
                country_codes = extract_country_codes(record)

                # Attach helper metadata for advanced checks
                record["_file_path"] = rel_file_path
                record["_country_codes"] = country_codes
                record["_directory"] = "entities"
                
                # Run all quality checks
                checks = [
                    check_missing_topics,
                    check_missing_tags,
                    check_missing_description,
                    check_missing_langs,
                    check_missing_endpoints,
                    check_software_expected_endpoints,
                    check_owner_info,
                    check_coverage,
                    check_placeholder_values,
                    check_urls,
                    check_required_fields,
                    check_identifiers,
                    check_license_completeness,
                    check_api_status_coherence,
                    check_content_types_access_mode,
                    check_language_validation,
                    check_coverage_normalization,
                    check_coverage_level_values,
                    check_owner_level_missing,
                    check_gov_coverage_country_mismatch,
                    check_endpoint_type_aliases,
                    check_topic_type_values,
                    check_language_reference,
                    check_access_mode_preferred,
                    check_content_type_values,
                    check_missing_rights_open_data,
                    check_software_normalization,
                    check_catalog_software_coherence,
                    check_tag_topic_hygiene,
                    check_description_quality,
                    check_uid_id_consistency,
                    check_contact_info,
                    check_status_directory_uid_consistency,
                    check_status_api_status_coherence_extended,
                    check_title_quality,
                    check_rights_completeness,
                    check_subregion_unk_placeholder,
                    check_subregion_iso3166_2,
                    check_access_mode_values,
                    check_catalog_type_values,
                    check_status_values,
                    check_api_status_values,
                    check_trust_score_bounds,
                    check_identifier_urls,
                    check_rights_urls,
                    check_catalog_type_directory,
                    check_nested_field_types,
                    check_country_codes,
                    check_country_subregion_name_consistency,
                    check_unknown_country_macroregion,
                    check_owner_type_values,
                    check_path_country_consistency,
                    check_is_national_flag,
                ]
                
                for check_func in checks:
                    result = check_func(record)
                    if result:
                        primary_country = country_codes[0] if country_codes else "UNKNOWN"
                        
                        if isinstance(result, list):
                            for issue in result:
                                issue["file_path"] = rel_file_path
                                issue["record_id"] = record_id
                                issue["priority"] = get_priority_level(issue["issue_type"])
                                issue["country_code"] = primary_country
                                
                                # Add to all_issues once (for full/priority reports) - use primary country
                                all_issues.append(issue)
                                
                                # Add unique issue to unique_record_issues (for primary priority report)
                                unique_record_issues.append(issue)
                                
                                # Add to record_issues with all country codes (for country reports)
                                for country_code in country_codes:
                                    issue_copy = issue.copy()
                                    issue_copy["country_code"] = country_code
                                    record_issues.append(issue_copy)
                        else:
                            result["file_path"] = rel_file_path
                            result["record_id"] = record_id
                            result["priority"] = get_priority_level(result["issue_type"])
                            result["country_code"] = primary_country
                            
                            # Add to all_issues once (for full/priority reports) - use primary country
                            all_issues.append(result)
                            
                            # Add unique issue to unique_record_issues (for primary priority report)
                            unique_record_issues.append(result)
                            
                            # Add to record_issues with all country codes (for country reports)
                            for country_code in country_codes:
                                result_copy = result.copy()
                                result_copy["country_code"] = country_code
                                record_issues.append(result_copy)
                
                if record_issues:
                    # Store record info with primary country code and all country codes
                    primary_country = country_codes[0] if country_codes else "UNKNOWN"
                    records_with_issues[record_id] = {
                        "file_path": rel_file_path,
                        "issues": record_issues,  # This contains issues with all country codes
                        "unique_issues": unique_record_issues,  # Unique issues per record
                        "country_code": primary_country,
                        "all_country_codes": country_codes,  # Store all countries for this record
                    }

                # Collect metadata for cross-record duplicate detection
                link = record.get("link")
                identifier_urls = []
                for ident in record.get("identifiers") or []:
                    if isinstance(ident, dict) and ident.get("url"):
                        identifier_urls.append(ident["url"])
                owner = record.get("owner") or {}
                owner_location = owner.get("location") or {}
                owner_country_obj = owner_location.get("country") or {}
                owner_country = (
                    owner_country_obj.get("id")
                    if isinstance(owner_country_obj, dict)
                    else None
                )
                properties = record.get("properties") or {}
                description = record.get("description")
                records_metadata.append(
                    {
                        "record_id": record_id,
                        "file_path": rel_file_path,
                        "country_codes": country_codes if country_codes else ["UNKNOWN"],
                        "link": link,
                        "identifier_urls": identifier_urls,
                        "description": description if isinstance(description, str) else "",
                        "catalog_type": record.get("catalog_type"),
                        "owner_country": owner_country,
                        "is_national": properties.get("is_national") is True,
                    }
                )
                    
            except yaml.YAMLError as e:
                logger.warning(f"YAML parsing error in {filename}: {str(e)}")
            except Exception as e:
                logger.warning(f"Error processing {filename}: {str(e)}")

    # Detect duplicate links across records
    link_to_records = {}
    normalized_link_to_records = {}

    for meta in records_metadata:
        link = meta.get("link")
        if link:
            link_to_records.setdefault(link, []).append(meta)
            normalized = canonicalize_url(link)
            if normalized:
                normalized_link_to_records.setdefault(normalized, []).append(meta)

    def _ensure_record_entry(record_id, file_path, country_codes):
        primary_country = country_codes[0] if country_codes else "UNKNOWN"
        if record_id not in records_with_issues:
            records_with_issues[record_id] = {
                "file_path": file_path,
                "issues": [],
                "unique_issues": [],
                "country_code": primary_country,
                "all_country_codes": country_codes if country_codes else [primary_country],
            }
        return records_with_issues[record_id]

    def _emit_cross_record_issue(base_issue, meta):
        record_id = meta["record_id"]
        file_path = meta["file_path"]
        country_codes = meta["country_codes"] or ["UNKNOWN"]
        all_issues.append(base_issue)
        entry = _ensure_record_entry(record_id, file_path, country_codes)
        entry["unique_issues"].append(base_issue)
        for country_code in entry.get("all_country_codes", country_codes):
            issue_copy = base_issue.copy()
            issue_copy["country_code"] = country_code
            entry["issues"].append(issue_copy)

    # Same catalog id used in multiple file paths
    id_to_metas = {}
    for meta in records_metadata:
        rid = meta.get("record_id")
        if rid and rid != "unknown":
            id_to_metas.setdefault(rid, []).append(meta)

    for record_id, metas in id_to_metas.items():
        unique_paths = {m.get("file_path") for m in metas if m.get("file_path")}
        if len(unique_paths) <= 1:
            continue
        file_paths = sorted(unique_paths)
        for meta in metas:
            country_codes = meta["country_codes"] or ["UNKNOWN"]
            base_issue = {
                "issue_type": "DUPLICATE_RECORD_ID",
                "field": "id",
                "current_value": {
                    "record_id": record_id,
                    "file_paths": file_paths,
                },
                "suggested_action": (
                    f"Catalog id '{record_id}' appears in multiple files "
                    f"({', '.join(file_paths)}). Keep one file and remove or rename the other."
                ),
                "file_path": meta["file_path"],
                "record_id": record_id,
                "priority": get_priority_level("DUPLICATE_RECORD_ID"),
                "country_code": country_codes[0],
            }
            _emit_cross_record_issue(base_issue, meta)

    # Duplicate links
    for link, metas in link_to_records.items():
        if not link or len(metas) <= 1:
            continue

        record_ids_for_link = [m["record_id"] for m in metas]
        keeper = choose_duplicate_keeper(metas)
        keeper_id = keeper.get("record_id") if keeper else None

        for meta in metas:
            country_codes = meta["country_codes"] or ["UNKNOWN"]
            is_keeper = meta.get("record_id") == keeper_id and meta.get("file_path") == (
                keeper.get("file_path") if keeper else None
            )
            action = (
                f"Preferred keeper is '{keeper_id}' ({keeper.get('link')}). "
                "Merge or delete the other duplicate(s)."
                if keeper_id
                else (
                    "Multiple records share the same portal link; review them and "
                    "deduplicate or clarify distinct roles."
                )
            )
            if is_keeper:
                action = (
                    f"This record is the preferred keeper for link duplicates among "
                    f"{record_ids_for_link}. Keep this entry and merge/delete the others."
                )

            base_issue = {
                "issue_type": "DUPLICATE_LINK",
                "field": "link",
                "current_value": {
                    "link": link,
                    "record_ids": record_ids_for_link,
                    "preferred_keeper": keeper_id,
                    "is_preferred_keeper": is_keeper,
                },
                "suggested_action": action,
                "file_path": meta["file_path"],
                "record_id": meta["record_id"],
                "priority": get_priority_level("DUPLICATE_LINK"),
                "country_code": country_codes[0],
            }
            _emit_cross_record_issue(base_issue, meta)

    # Duplicate links by canonicalized URL
    for normalized_link, metas in normalized_link_to_records.items():
        if not normalized_link or len(metas) <= 1:
            continue

        unique_raw_links = {m.get("link") for m in metas if m.get("link")}
        # exact duplicates are handled above; normalized rule focuses on canonical-only collisions
        if len(unique_raw_links) <= 1:
            continue

        record_ids_for_link = [m["record_id"] for m in metas]
        keeper = choose_duplicate_keeper(metas)
        keeper_id = keeper.get("record_id") if keeper else None

        for meta in metas:
            country_codes = meta["country_codes"] or ["UNKNOWN"]
            is_keeper = meta.get("record_id") == keeper_id and meta.get("file_path") == (
                keeper.get("file_path") if keeper else None
            )
            action = (
                f"Preferred keeper is '{keeper_id}' ({keeper.get('link') if keeper else ''}). "
                "Canonicalize links to match the keeper and merge/delete duplicates."
                if keeper_id
                else (
                    "Multiple records resolve to the same canonical URL; review "
                    "http/https, trailing slash, and host variants and deduplicate."
                )
            )
            if is_keeper:
                action = (
                    f"This record is the preferred keeper for normalized link "
                    f"{normalized_link}. Keep this entry and merge/delete the others."
                )

            base_issue = {
                "issue_type": "DUPLICATE_LINK_NORMALIZED",
                "field": "link",
                "current_value": {
                    "normalized_link": normalized_link,
                    "raw_link": meta.get("link"),
                    "record_ids": record_ids_for_link,
                    "preferred_keeper": keeper_id,
                    "is_preferred_keeper": is_keeper,
                },
                "suggested_action": action,
                "file_path": meta["file_path"],
                "record_id": meta["record_id"],
                "priority": get_priority_level("DUPLICATE_LINK_NORMALIZED"),
                "country_code": country_codes[0],
            }
            _emit_cross_record_issue(base_issue, meta)

    # Duplicate identifier URLs by canonicalized URL (across records)
    ident_canon_to_records = {}
    for meta in records_metadata:
        seen_canon = set()
        for raw_url in meta.get("identifier_urls") or []:
            normalized = canonicalize_url(raw_url)
            if not normalized or normalized in seen_canon:
                continue
            seen_canon.add(normalized)
            ident_canon_to_records.setdefault(normalized, []).append(
                {"meta": meta, "raw_url": raw_url}
            )

    for normalized_url, hits in ident_canon_to_records.items():
        record_ids = sorted({h["meta"]["record_id"] for h in hits})
        if len(record_ids) <= 1:
            continue
        for hit in hits:
            meta = hit["meta"]
            country_codes = meta["country_codes"] or ["UNKNOWN"]
            base_issue = {
                "issue_type": "DUPLICATE_IDENTIFIER_URL_NORMALIZED",
                "field": "identifiers[].url",
                "current_value": {
                    "normalized_url": normalized_url,
                    "raw_url": hit["raw_url"],
                    "record_ids": record_ids,
                },
                "suggested_action": (
                    "Canonical identifier URL is shared with another catalog; "
                    "confirm they are the same catalog or drop the duplicate identifier."
                ),
                "file_path": meta["file_path"],
                "record_id": meta["record_id"],
                "priority": get_priority_level("DUPLICATE_IDENTIFIER_URL_NORMALIZED"),
                "country_code": country_codes[0],
            }
            _emit_cross_record_issue(base_issue, meta)

    for corpus_issue, meta in iter_is_national_excess_issues(records_metadata):
        _emit_cross_record_issue(corpus_issue, meta)
    for corpus_issue, meta in iter_boilerplate_description_issues(records_metadata):
        _emit_cross_record_issue(corpus_issue, meta)

    # Group issues by country (for country reports - include issues for all countries a record spans)
    issues_by_country = {}
    records_by_country = {}
    
    # Process records_with_issues to get all country-specific issues
    for record_id, record_data in records_with_issues.items():
        # Get all country codes this record spans
        record_country_codes = record_data.get("all_country_codes", [record_data.get("country_code", "UNKNOWN")])
        
        # For each country, add the record's issues
        for country_code in record_country_codes:
            if country_code not in records_by_country:
                records_by_country[country_code] = {}
                issues_by_country[country_code] = []
            
            # Create a country-specific record entry
            country_record_data = {
                "file_path": record_data["file_path"],
                "issues": [issue for issue in record_data["issues"] if issue.get("country_code") == country_code],
                "country_code": country_code,
            }
            records_by_country[country_code][record_id] = country_record_data
            
            # Add issues for this country
            for issue in record_data["issues"]:
                if issue.get("country_code") == country_code:
                    issues_by_country[country_code].append(issue)
    
    # Group issues by priority
    issues_by_priority = {}
    for issue in all_issues:
        priority = issue.get("priority", "MEDIUM")
        if priority not in issues_by_priority:
            issues_by_priority[priority] = []
        issues_by_priority[priority].append(issue)

    # Group issues by type (for rule reports)
    issues_by_type = {}
    for issue in all_issues:
        issue_type = issue["issue_type"]
        if issue_type not in issues_by_type:
            issues_by_type[issue_type] = []
        issues_by_type[issue_type].append(issue)
    
    # Generate all reports
    typer.echo("\nGenerating reports...")
    
    # Full report (text)
    full_report_path = os.path.join(output_dir, "full_report.txt")
    generate_full_report(all_issues, records_with_issues, total_records, full_report_path)
    typer.echo(f"  Full report (text): {full_report_path}")
    
    # Full report (JSONL) - structured output for automated processing
    full_report_jsonl_path = os.path.join(output_dir, "full_report.jsonl")
    jsonl_count = 0
    with open(full_report_jsonl_path, "w", encoding="utf8") as f:
        for issue in all_issues:
            try:
                # Ensure all values are JSON-serializable
                json_issue = {
                    "issue_type": issue.get("issue_type"),
                    "field": issue.get("field"),
                    "current_value": issue.get("current_value"),
                    "suggested_action": issue.get("suggested_action"),
                    "file_path": issue.get("file_path"),
                    "record_id": issue.get("record_id"),
                    "priority": issue.get("priority"),
                    "country_code": issue.get("country_code"),
                }
                f.write(json.dumps(json_issue, ensure_ascii=False) + "\n")
                jsonl_count += 1
            except (TypeError, ValueError) as e:
                logger.warning(f"Failed to serialize issue for record {issue.get('record_id', 'unknown')}: {str(e)}")
    typer.echo(f"  Full report (JSONL): {full_report_jsonl_path} ({jsonl_count} issues)")
    
    # Primary priority report (JSONL) - records with most errors (at least 3 issues)
    primary_priority_path = os.path.join(output_dir, "primary_priority.jsonl")
    # Filter records with at least 3 issues, then sort by number of unique issues (descending), then by priority breakdown
    filtered_records = [
        (record_id, record_data)
        for record_id, record_data in records_with_issues.items()
        if len(record_data.get("unique_issues", [])) >= 3
    ]
    sorted_records = sorted(
        filtered_records,
        key=lambda x: (
            len(x[1].get("unique_issues", [])),  # Primary sort: number of unique issues
            sum(1 for issue in x[1].get("unique_issues", []) if issue.get("priority") == "CRITICAL"),  # Secondary: critical issues
            sum(1 for issue in x[1].get("unique_issues", []) if issue.get("priority") == "IMPORTANT"),  # Tertiary: important issues
        ),
        reverse=True
    )
    
    priority_count = 0
    with open(primary_priority_path, "w", encoding="utf8") as f:
        for record_id, record_data in sorted_records:
            try:
                unique_issues = record_data.get("unique_issues", [])
                
                # Count issues by priority
                priority_counts = {}
                for issue in unique_issues:
                    priority = issue.get("priority", "MEDIUM")
                    priority_counts[priority] = priority_counts.get(priority, 0) + 1
                
                # Create structured record entry
                json_record = {
                    "record_id": record_id,
                    "file_path": record_data["file_path"],
                    "country_code": record_data.get("country_code", "UNKNOWN"),
                    "all_country_codes": record_data.get("all_country_codes", []),
                    "total_issues": len(unique_issues),
                    "priority_counts": priority_counts,
                    "issues": [
                        {
                            "issue_type": issue.get("issue_type"),
                            "field": issue.get("field"),
                            "priority": issue.get("priority"),
                            "current_value": issue.get("current_value"),
                            "suggested_action": issue.get("suggested_action"),
                        }
                        for issue in unique_issues
                    ],
                }
                f.write(json.dumps(json_record, ensure_ascii=False) + "\n")
                priority_count += 1
            except (TypeError, ValueError) as e:
                logger.warning(f"Failed to serialize record {record_id} for primary priority report: {str(e)}")
    typer.echo(f"  Primary priority report (JSONL): {primary_priority_path} ({priority_count} records)")
    
    # Country reports
    generate_country_reports(issues_by_country, records_by_country, output_dir)
    country_count = len([c for c in issues_by_country.keys() if issues_by_country[c]])
    typer.echo(f"  Country reports: {country_count} files in {os.path.join(output_dir, 'countries')}")
    
    # Priority reports
    generate_priority_reports(issues_by_priority, output_dir)
    priority_count = len([p for p in issues_by_priority.keys() if issues_by_priority[p]])
    typer.echo(f"  Priority reports: {priority_count} files in {os.path.join(output_dir, 'priorities')}")

    # Rule reports
    generate_rule_reports(issues_by_type, output_dir)
    rule_count = len([r for r in issues_by_type.keys() if issues_by_type[r]])
    typer.echo(f"  Rule reports: {rule_count} files in {os.path.join(output_dir, 'rules')}")

    # Consistency guard between aggregate outputs
    aggregate_count = len(all_issues)
    rules_aggregate_count = sum(len(v) for v in issues_by_type.values())
    if jsonl_count != aggregate_count or rules_aggregate_count != aggregate_count:
        typer.echo("Error: inconsistent issue counts across generated reports.")
        typer.echo(f"  all_issues: {aggregate_count}")
        typer.echo(f"  full_report.jsonl: {jsonl_count}")
        typer.echo(f"  rules/*.txt aggregate: {rules_aggregate_count}")
        raise typer.Exit(1)
    
    # Summary output
    typer.echo(f"\nAnalysis complete!")
    typer.echo(f"  Total records analyzed: {total_records}")
    typer.echo(f"  Total issues found: {len(all_issues)}")
    typer.echo(f"  Records with issues: {len(records_with_issues)}")
    typer.echo(f"  Countries affected: {country_count}")
    
    # Print summary by priority
    typer.echo("\nIssue summary by priority:")
    for priority in ["CRITICAL", "IMPORTANT", "MEDIUM", "LOW"]:
        if priority in issues_by_priority:
            count = len(issues_by_priority[priority])
            typer.echo(f"  {priority}: {count} issue" + ("s" if count != 1 else ""))
    
    # Print summary by issue type
    issues_by_type = {}
    for issue in all_issues:
        issue_type = issue["issue_type"]
        if issue_type not in issues_by_type:
            issues_by_type[issue_type] = []
        issues_by_type[issue_type].append(issue)
    
    typer.echo("\nIssue summary by type:")
    for issue_type in sorted(issues_by_type.keys()):
        count = len(issues_by_type[issue_type])
        priority = issues_by_type[issue_type][0].get("priority", "MEDIUM") if issues_by_type[issue_type] else "MEDIUM"
        typer.echo(f"  {issue_type} ({priority}): {count}")


@app.command()
def fix():
    """Fix all data quality issues using cursor-agent with detailed change tracking."""
    logger.info("Starting Cursor automation to fix all data quality issues...")
    logger.info("")
    
    # Check if cursor-agent is available
    try:
        subprocess.run(
            ["cursor-agent", "--version"],
            capture_output=True,
            timeout=5
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        logger.error("Error: cursor-agent is not installed or not in PATH")
        logger.error("Install it from: https://docs.cursor.com/tools/cli")
        raise typer.Exit(1)
    
    # Set up paths
    issues_file = os.path.join(_REPO_ROOT, "dataquality", "primary_priority.jsonl")
    
    # Read records
    logger.info(f"Reading issues from {issues_file}...")
    records = read_jsonl_issues(issues_file)
    
    if not records:
        logger.warning("No records with issues found.")
        return
    
    logger.info(f"Found {len(records)} records with issues to process.")
    logger.info("")
    
    # Initialize stats
    stats = SummaryStats()
    stats.total = len(records)
    
    # Process each record
    for index, record in enumerate(records):
        record_stats = process_record(record, stats, index, _REPO_ROOT)
        stats.records.append(record_stats)
        logger.info("")
    
    # Print summary
    logger.info("=" * 60)
    logger.info("Summary Report")
    logger.info("=" * 60)
    logger.info("")
    logger.info(f"Total records processed: {stats.total}")
    logger.info(f"Successfully updated: {stats.updated}")
    logger.info(f"No changes detected: {stats.no_change}")
    logger.info(f"Failed: {stats.failed}")
    logger.info("")
    
    # Print change statistics
    if stats.updated > 0:
        logger.info("Change Statistics:")
        logger.info(f"  Total fields added: {stats.total_fields_added}")
        logger.info(f"  Total fields modified: {stats.total_fields_modified}")
        logger.info(f"  Total fields removed: {stats.total_fields_removed}")
        logger.info("")
        
        # Find most commonly changed fields
        field_changes = defaultdict(int)
        for record_stat in stats.records:
            if record_stat.changes_detail:
                for change_type in ["added", "modified", "removed"]:
                    for change in record_stat.changes_detail.get(change_type, []):
                        field_changes[change["path"]] += 1
        
        if field_changes:
            logger.info("Most commonly changed fields:")
            sorted_fields = sorted(field_changes.items(), key=lambda x: x[1], reverse=True)
            for field_path, count in sorted_fields[:10]:
                logger.info(f"  {field_path}: {count} change(s)")
            logger.info("")
        
        # Find records with most changes
        records_by_changes = []
        for record_stat in stats.records:
            if record_stat.changes_detail:
                total_changes = (
                    len(record_stat.changes_detail.get("added", [])) +
                    len(record_stat.changes_detail.get("modified", [])) +
                    len(record_stat.changes_detail.get("removed", []))
                )
                records_by_changes.append((record_stat, total_changes))
        
        if records_by_changes:
            records_by_changes.sort(key=lambda x: x[1], reverse=True)
            logger.info("Records with most changes:")
            for record_stat, change_count in records_by_changes[:5]:
                logger.info(f"  {record_stat.record_id} ({record_stat.file_path}): {change_count} change(s)")
            logger.info("")
    
    # Return exit code based on results
    if stats.failed > 0:
        raise typer.Exit(1)


@app.command()
def country_report():
    """Country report"""
    import duckdb
    from rich.console import Console
    from rich.table import Table

    #    data = load_jsonl(os.path.join(DATASETS_DIR, 'full.jsonl'))
    ids = (
        duckdb.sql(
            "select distinct(unnest(coverage).location.country.id) as id from '%s';"
            % (os.path.join(DATASETS_DIR, "full.parquet"))
        )
        .df()
        .id.tolist()
    )
    #    ids = duckdb.sql("select distinct(unnest(source.countries).id) as id from '%s' where source.catalog_type != 'Indicators catalog';" % (os.path.join("../../cdi-data/search", 'dateno.parquet'))).df().id.tolist()
    #    print(ids)
    reg_countries = set(ids)
    countries_data = {}
    tlds_data = {}
    #    for row in data:
    #        if 'owner' in row.keys() and 'location' in row['owner'].keys():
    #            if row['owner']['location']['country']['id'] not in reg_countries:
    #                reg_countries.add(row['owner']['location']['country']['id'])
    #        if 'coverage' in row.keys():
    #            for loc in row['coverage']:
    #                if loc['location']['country']['id'] not in reg_countries:
    #                    reg_countries.add(loc['location']['country']['id'])

    f = open(os.path.join(_REPO_ROOT, "data", "reference", "countries.csv"), "r", encoding="utf8")
    reader = csv.DictReader(f)
    for row in reader:
        if row["status"] == "UN member state":
            countries_data[row["alpha2"]] = row
    wb_countries = set(countries_data.keys())
    all_set = wb_countries.difference(reg_countries)
    #    all_set = wb_countries.intersection(reg_countries)
    table = Table(title="Missing countries report")
    table.add_column("Alpha-2", justify="right", style="cyan", no_wrap=True)
    table.add_column("Name", style="magenta")
    table.add_column("Internet TLD", style="magenta")
    n = 0
    for row_id in all_set:
        item = [row_id, countries_data[row_id]["name"], countries_data[row_id]["cctld"]]
        #        item = [row_id, row_id]
        table.add_row(*item)
        n += 1
    table.add_section()
    table.add_row("Total", str(n))
    console = Console()
    console.print(table)
    f = open("countries_report", "w", encoding="utf8")
    writer = csv.writer(f)
    writer.writerow(["code", "name", "tld"])
    for row_id in all_set:
        item = [row_id, countries_data[row_id]["name"], countries_data[row_id]["cctld"]]
        writer.writerow(item)
    f.close()


if __name__ == "__main__":
    app()
