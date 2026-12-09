#!/usr/bin/env python3
"""
Audit the endpoints of GeoNetwork catalog records and drop the ones that do not
work for an anonymous client.

Many GeoNetwork endpoints in the registry were generated from a fixed template
and never checked against the live server. On GeoNetwork 4 instances the
OpenAPI, OpenSearch and OAI-PMH URLs often redirect anonymous users to
/geonetwork/signin, and the GeoNetwork 3 search API /srv/eng/q is gone. The
records still say access_mode: open, so these endpoints mislead harvesters.

Three steps:

1. ``probe``: GET every endpoint URL of every record with software.id
   geonetwork. The probe sends ``Accept: application/xml, application/json``,
   verifies TLS and does not follow redirects. A redirect that does not go to a
   sign-in page is probed again at its target, hop by hop. A URL whose TLS
   check fails under requests/certifi is probed again with curl, which uses the
   system trust store. Raw results go to a JSONL file.
2. ``report``: classify each endpoint from the probe results and write a
   CSV report (one row per record and endpoint) and a Markdown summary. This is
   the dry run: no YAML changes.
3. ``apply``: remove the endpoints that the report marks ``drop``. The edit
   deletes the endpoint's lines from the YAML text, so the rest of the file
   keeps its formatting, and then checks the result with the safe loader.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Iterator, Optional
from urllib.parse import urlparse

import requests
import typer
import yaml

from check_liveness import USER_AGENT, probe_records
from dpr.yaml_io import Loader, iter_yaml_files

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENTITIES = REPO_ROOT / "data" / "entities"
DEFAULT_PROBE = REPO_ROOT / "dataquality" / "geonetwork_endpoints_probe.jsonl"
DEFAULT_REPORT = REPO_ROOT / "dataquality" / "geonetwork_endpoints_audit.csv"
DEFAULT_SUMMARY = REPO_ROOT / "dataquality" / "geonetwork_endpoints_audit.md"

ACCEPT = "application/xml, application/json"
MAX_HOPS = 5

# A redirect to one of these paths asks the client to sign in.
SIGNIN_RE = re.compile(
    r"signin|login|logon|/cas/|/protocol/openid-connect/auth|/oauth2?/authorize|/saml",
    re.IGNORECASE,
)

TLS_ERROR_TOKENS = ("sslerror", "certificate verify failed", "certificate_verify_failed")

REPORT_FIELDS = [
    "record_id",
    "file",
    "endpoint_index",
    "type",
    "url",
    "http_status",
    "location",
    "final_url",
    "final_status",
    "probed_via",
    "action",
    "reason",
]

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)


# --- records -----------------------------------------------------------------


def iter_geonetwork_endpoints(entities_dir: Path) -> Iterator[dict]:
    """Yield one row per endpoint of every record with software.id geonetwork."""
    for path in iter_yaml_files(entities_dir):
        with open(path, encoding="utf-8") as handle:
            record = yaml.load(handle, Loader=Loader)
        if not isinstance(record, dict):
            continue
        if (record.get("software") or {}).get("id") != "geonetwork":
            continue
        for index, endpoint in enumerate(record.get("endpoints") or []):
            if not isinstance(endpoint, dict):
                continue
            yield {
                "record_id": record.get("id"),
                "uid": record.get("uid") or "",
                "file": str(Path(path).resolve().relative_to(REPO_ROOT)),
                "endpoint_index": index,
                "type": endpoint.get("type") or "",
                "url": (endpoint.get("url") or "").strip(),
            }


# --- probing -----------------------------------------------------------------


def is_signin(url: Optional[str]) -> bool:
    """True when a redirect target is a sign-in or login page.

    Matches sign-in paths (GeoNetwork /signin, CAS /cas/login, ...) and the
    ``?login`` query that geOrchestra's security proxy uses.
    """
    if not url:
        return False
    parsed = urlparse(url)
    if SIGNIN_RE.search(parsed.path):
        return True
    return "login" in {part.split("=", 1)[0].lower() for part in parsed.query.split("&") if part}


def is_tls_error(error: Optional[str]) -> bool:
    lowered = (error or "").lower()
    return any(token in lowered for token in TLS_ERROR_TOKENS)


def _endpoint_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": ACCEPT})
    return session


def curl_probe(url: str, timeout: float) -> dict:
    """GET url with curl (system trust store, TLS verified, no redirects)."""
    command = [
        "curl",
        "--silent",
        "--show-error",
        "--output",
        "/dev/null",
        "--max-time",
        str(int(timeout)),
        "--user-agent",
        USER_AGENT,
        "--header",
        f"Accept: {ACCEPT}",
        "--write-out",
        "%{http_code}\t%{redirect_url}",
        url,
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        return {"http_code": None, "error": "curl: " + " ".join(completed.stderr.split()), "location": None}
    code, _, location = completed.stdout.partition("\t")
    return {"http_code": int(code) if code.isdigit() else None, "error": None, "location": location or None}


def probe_urls(urls: list[str], work_path: Path, workers: int, timeout: float, retries: int, delay: float) -> dict:
    """Probe each URL once with a plain GET and no redirects.

    Returns {url: {"http_code", "error", "location", "via"}}.
    """
    records = [{"uid": "", "link": url} for url in urls]
    results = probe_records(
        records,
        work_path,
        workers=workers,
        timeout=timeout,
        retries=retries,
        delay=delay,
        progress_every=250,
        session_factory=_endpoint_session,
        methods=("GET",),
        allow_redirects=False,
    )
    probed: dict[str, dict] = {}
    for result in results:
        location = None
        if result.http_code is not None and 300 <= result.http_code < 400:
            location = result.final_url
        probed[result.link] = {
            "http_code": result.http_code,
            "error": result.error,
            "location": location,
            "via": "requests",
        }
    tls_failed = [url for url, row in probed.items() if is_tls_error(row["error"])]
    if tls_failed:
        logger.info("Rechecking %d URLs that fail TLS under certifi with curl", len(tls_failed))
    for url in tls_failed:
        row = curl_probe(url, timeout)
        row["via"] = "curl"
        row["certifi_error"] = probed[url]["error"]
        probed[url] = row
    return probed


@app.command("probe")
def probe_command(
    entities: Annotated[str, typer.Option("--entities", help="Entities directory")] = str(DEFAULT_ENTITIES),
    output: Annotated[str, typer.Option("--output", help="Raw probe results (JSONL)")] = str(DEFAULT_PROBE),
    timeout: Annotated[float, typer.Option("--timeout", help="Per-request timeout seconds")] = 20.0,
    retries: Annotated[int, typer.Option("--retries", help="Retries on timeout/5xx")] = 1,
    delay: Annotated[float, typer.Option("--delay", help="Pause after each probe of a host, seconds")] = 0.2,
    workers: Annotated[int, typer.Option("--workers", help="Parallel probes (one at a time per host)")] = 24,
) -> None:
    """GET every GeoNetwork endpoint URL without following redirects."""
    endpoints = list(iter_geonetwork_endpoints(Path(entities)))
    pending = sorted({row["url"] for row in endpoints if row["url"]})
    logger.info("%d endpoints, %d distinct URLs", len(endpoints), len(pending))

    output_path = Path(output)
    work_path = output_path.with_name(output_path.stem + ".partial.jsonl")
    results: dict[str, dict] = {}
    for hop in range(MAX_HOPS + 1):
        batch = [url for url in pending if url not in results]
        if not batch:
            break
        logger.info("Hop %d: probing %d URLs", hop, len(batch))
        found = probe_urls(batch, work_path, workers, timeout, retries, delay)
        results.update(found)
        pending = sorted(
            {
                row["location"]
                for row in found.values()
                if row["location"] and not is_signin(row["location"])
            }
        )
    work_path.unlink(missing_ok=True)

    checked_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for url in sorted(results):
            row = {"url": url, **results[url], "checked_at": checked_at}
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    typer.echo(f"Wrote {len(results)} probe results to {output_path}")


# --- classification ----------------------------------------------------------


def follow_chain(url: str, results: dict) -> list[tuple[str, dict]]:
    """Return [(url, probe row), ...] from url through its redirects."""
    chain: list[tuple[str, dict]] = []
    seen: set[str] = set()
    current: Optional[str] = url
    while current and current not in seen and current in results and len(chain) <= MAX_HOPS:
        seen.add(current)
        row = results[current]
        chain.append((current, row))
        code = row.get("http_code")
        location = row.get("location")
        if code is None or not 300 <= code < 400 or not location or is_signin(location):
            break
        current = location
    return chain


def _path_tail(url: str) -> str:
    return urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]


def is_records_without_id(url: str) -> bool:
    """True for /srv/api/records with no record id after it."""
    return urlparse(url).path.rstrip("/").endswith("/srv/api/records")


def classify(endpoint: dict, results: dict) -> dict:
    """Decide keep or drop for one endpoint. Returns the report columns."""
    url = endpoint["url"]
    etype = endpoint["type"]
    path = urlparse(url).path.rstrip("/")
    chain = follow_chain(url, results)
    first = chain[0][1] if chain else {}
    last_url, last = chain[-1] if chain else (url, {})
    columns = {
        "http_status": first.get("http_code") if chain else "",
        "location": first.get("location") or "" if chain else "",
        "final_url": last_url if len(chain) > 1 else "",
        "final_status": last.get("http_code") if chain else "",
        "probed_via": first.get("via", "") if chain else "",
    }

    def verdict(action: str, reason: str) -> dict:
        return {**columns, "action": action, "reason": reason}

    if etype == "csw202" and "/srv/api" in path:
        return verdict("drop", "csw202 URL is the GeoNetwork REST API, not a CSW GetCapabilities URL")
    if not chain:
        return verdict("keep", "not probed")

    code = last.get("http_code")
    error = last.get("error")
    location = last.get("location")
    tls_note = " (TLS fails under certifi, passes with curl)" if first.get("via") == "curl" and code else ""

    if code is not None and 300 <= code < 400 and is_signin(location):
        return verdict("drop", f"redirects to sign-in page {urlparse(location).path}{tls_note}")
    if code is None:
        if first.get("via") == "curl":
            return verdict("keep", "unreachable: TLS fails under certifi and curl")
        return verdict("keep", "unreachable: " + " ".join((error or "no response").split())[:120])
    if 200 <= code < 300:
        if len(chain) > 1 and _path_tail(last_url) != _path_tail(url):
            return verdict("keep", f"redirects to a web page, not the endpoint: {last_url}, left for review")
        return verdict("keep", f"answers {code}{tls_note}")
    if code == 401:
        return verdict("drop", f"answers 401, needs authentication{tls_note}")
    if code in (404, 410):
        return verdict("drop", f"answers {code}{tls_note}")
    if code == 400 and is_records_without_id(url):
        return verdict("drop", f"answers 400: /srv/api/records needs a record id{tls_note}")
    if code >= 500 and etype == "geonetwork:query":
        return verdict("drop", f"answers {code}: GeoNetwork 3 search API not served{tls_note}")
    return verdict("keep", f"answers {code}, left for review{tls_note}")


def load_probe(path: Path) -> dict:
    results: dict[str, dict] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                row = json.loads(line)
                results[row["url"]] = row
    return results


def _host(url: str) -> str:
    return urlparse(url).hostname or ""


def _bullets(items, empty: str = "None.") -> list[str]:
    return [f"- {item}" for item in items] or [empty]


def write_summary(rows: list[dict], checked_at: str, summary_path: Path) -> None:
    """Write the Markdown summary of a report."""
    drops = [row for row in rows if row["action"] == "drop"]
    by_type = Counter(row["type"] for row in drops)
    by_reason = Counter(re.sub(r" /\S+| \(.*\)", "", row["reason"]) for row in drops)
    kept = Counter(re.sub(r" \(.*\)|: .*|, left.*", "", row["reason"]) for row in rows if row["action"] == "keep")

    by_file: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_file[row["file"]].append(row)
    emptied = sorted(path for path, items in by_file.items() if all(row["action"] == "drop" for row in items))
    web_pages = sorted(
        {(row["file"], row["final_url"]) for row in rows if row["reason"].startswith("redirects to a web page")}
    )
    curl_hosts = {_host(row["url"]) for row in rows if row["probed_via"] == "curl"}
    tls_ok = sorted(h for h in curl_hosts if any(r["final_status"] for r in rows if _host(r["url"]) == h))
    tls_bad = sorted(curl_hosts - set(tls_ok))
    forbidden = sorted({_host(row["url"]) for row in rows if row["reason"].startswith("answers 403")})
    unreachable = sorted(
        {_host(row["url"]) for row in rows if row["reason"].startswith("unreachable") and row["probed_via"] != "curl"}
    )

    lines = [
        "# GeoNetwork endpoint audit",
        "",
        f"Probed on {checked_at} with `python scripts/audit_geonetwork_endpoints.py probe`,",
        "classified with `report` and applied with `apply --write`. Each endpoint URL got one",
        "GET with `Accept: application/xml, application/json`, TLS verification on and no",
        "automatic redirects. A redirect that did not go to a sign-in page was probed again",
        "at its target. Per-endpoint rows: `geonetwork_endpoints_audit.csv`.",
        "",
        f"- Records with `software.id: geonetwork`: {len(by_file)}",
        f"- Endpoints checked: {len(rows)}",
        f"- Endpoints dropped: {len(drops)} in {len({row['file'] for row in drops})} records",
        "",
        "## Dropped, by endpoint type",
        "",
        "| Type | Endpoints |",
        "|---|---:|",
        *[f"| `{etype}` | {count} |" for etype, count in by_type.most_common()],
        "",
        "## Dropped, by reason",
        "",
        "| Reason | Endpoints |",
        "|---|---:|",
        *[f"| {reason} | {count} |" for reason, count in by_reason.most_common()],
        "",
        "## Kept, by reason",
        "",
        "403 and 5xx answers, redirect loops and unreachable hosts are left in place:",
        "they may be a block on the probe, a maintenance window or a host problem.",
        "",
        "| Reason | Endpoints |",
        "|---|---:|",
        *[f"| {reason} | {count} |" for reason, count in kept.most_common()],
        "",
        "## Records left with no endpoints",
        "",
        "Every endpoint of these records failed. The catalog may have moved to another",
        "host or path; review the record's `link`.",
        "",
        *_bullets(f"`{path}`" for path in emptied),
        "",
        "## Endpoints that redirect to a web page",
        "",
        "The endpoint URL redirects to a catalog UI, a home page or a maintenance page,",
        "which answers 200. Kept; the record probably needs a new `link` or status.",
        "",
        *_bullets(f"`{path}` -> {url}" for path, url in web_pages),
        "",
        "## Hosts that fail TLS under requests/certifi but pass with curl",
        "",
        "Not broken records. Their endpoints were classified from the curl answer.",
        "",
        *_bullets(f"`{host}`" for host in tls_ok),
        "",
        "## Hosts that fail TLS under both certifi and curl",
        "",
        *_bullets(f"`{host}`" for host in tls_bad),
        "",
        "## Hosts that answer 403 to the probe",
        "",
        *_bullets(f"`{host}`" for host in forbidden),
        "",
        "## Unreachable hosts (timeout, DNS or connection error)",
        "",
        *_bullets(f"`{host}`" for host in unreachable),
        "",
    ]
    summary_path.write_text("\n".join(lines), encoding="utf-8")


@app.command("report")
def report_command(
    entities: Annotated[str, typer.Option("--entities", help="Entities directory")] = str(DEFAULT_ENTITIES),
    probe_file: Annotated[str, typer.Option("--probe", help="Raw probe results (JSONL)")] = str(DEFAULT_PROBE),
    output: Annotated[str, typer.Option("--output", help="Report CSV")] = str(DEFAULT_REPORT),
    summary: Annotated[str, typer.Option("--summary", help="Report summary (Markdown)")] = str(DEFAULT_SUMMARY),
) -> None:
    """Classify every endpoint from the probe results (dry run, no YAML edits)."""
    probe_path = Path(probe_file)
    results = load_probe(probe_path)
    rows = []
    for endpoint in iter_geonetwork_endpoints(Path(entities)):
        row = {key: endpoint[key] for key in ("record_id", "file", "endpoint_index", "type", "url")}
        row.update(classify(endpoint, results))
        rows.append(row)

    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    checked_at = min((row.get("checked_at", "") for row in results.values()), default="")[:10]
    write_summary(rows, checked_at, Path(summary))

    actions = Counter(row["action"] for row in rows)
    typer.echo(f"Wrote {len(rows)} rows to {output_path}")
    for action, count in sorted(actions.items()):
        typer.echo(f"  {action}: {count}")


# --- applying ----------------------------------------------------------------


def _endpoint_items(lines: list[str]) -> tuple[int, int, int, list[tuple[int, int]]]:
    """Locate the top-level endpoints list in YAML lines.

    Returns (key line, list indent, end line, [(item start, item end), ...]).
    """
    start = next((i for i, line in enumerate(lines) if re.match(r"^endpoints:\s*$", line)), None)
    if start is None:
        raise ValueError("no block-style top-level endpoints list")
    indent = None
    items: list[tuple[int, int]] = []
    end = len(lines)
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if not line.strip():
            continue
        if indent is None:
            match = re.match(r"^( *)- ", line)
            if not match:
                raise ValueError("endpoints list does not start with an item")
            indent = len(match.group(1))
        if line.startswith(" " * indent + "- "):
            if items:
                items[-1] = (items[-1][0], i)
            items.append((i, None))
        elif not line.startswith(" " * (indent + 2)):
            end = i
            break
    if items:
        items[-1] = (items[-1][0], end)
    return start, indent or 0, end, items


def remove_endpoints(text: str, drop: list[tuple[str, str]]) -> str:
    """Delete the endpoints whose (type, url) are listed in drop from YAML text.

    Only the lines of the dropped items change. If no endpoint is left, the key
    becomes ``endpoints: []``.
    """
    lines = text.splitlines(keepends=True)
    start, indent, end, items = _endpoint_items(lines)
    wanted = Counter(drop)
    remove_ranges = []
    for item_start, item_end in items:
        block = "".join(line[indent:] if line.strip() else line for line in lines[item_start:item_end])
        parsed = yaml.load(block, Loader=Loader)
        endpoint = parsed[0] if isinstance(parsed, list) and parsed else {}
        key = ((endpoint.get("type") or ""), (endpoint.get("url") or "").strip())
        if wanted[key] > 0:
            wanted[key] -= 1
            remove_ranges.append((item_start, item_end))
    missing = +wanted
    if missing:
        raise ValueError(f"endpoints not found: {sorted(missing)}")
    removed = {i for item_start, item_end in remove_ranges for i in range(item_start, item_end)}
    kept_lines = [line for i, line in enumerate(lines) if i not in removed]
    if len(remove_ranges) == len(items):
        kept_lines[start] = "endpoints: []\n"
    return "".join(kept_lines)


def apply_to_file(path: Path, drop: list[tuple[str, str]], write: bool) -> int:
    """Remove endpoints from one YAML file and check the result. Returns count."""
    text = path.read_text(encoding="utf-8")
    before = yaml.load(text, Loader=Loader)
    new_text = remove_endpoints(text, drop)
    after = yaml.load(new_text, Loader=Loader)

    remaining = Counter(drop)
    expected_endpoints = []
    for endpoint in before.get("endpoints") or []:
        key = ((endpoint.get("type") or ""), (endpoint.get("url") or "").strip())
        if remaining[key] > 0:
            remaining[key] -= 1
            continue
        expected_endpoints.append(endpoint)
    expected = {**before, "endpoints": expected_endpoints}
    if after != expected:
        raise ValueError(f"{path}: edited YAML does not match the expected record")
    if write:
        path.write_text(new_text, encoding="utf-8")
    return len(before.get("endpoints") or []) - len(expected_endpoints)


@app.command("apply")
def apply_command(
    report_file: Annotated[str, typer.Option("--report", help="Report CSV from the report command")] = str(
        DEFAULT_REPORT
    ),
    write: Annotated[bool, typer.Option("--write", help="Write the YAML files (default: dry run)")] = False,
) -> None:
    """Remove the endpoints that the report marks drop."""
    by_file: dict[str, list[tuple[str, str]]] = defaultdict(list)
    with Path(report_file).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["action"] == "drop":
                by_file[row["file"]].append((row["type"], row["url"]))
    total = 0
    for rel_path in sorted(by_file):
        removed = apply_to_file(REPO_ROOT / rel_path, by_file[rel_path], write=write)
        logger.debug("%s: %d endpoints", rel_path, removed)
        total += removed
    verb = "Removed" if write else "Would remove"
    typer.echo(f"{verb} {total} endpoints from {len(by_file)} files")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app()
