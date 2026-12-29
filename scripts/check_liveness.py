#!/usr/bin/env python3
"""
Probe catalog URL reachability and write a machine-readable liveness report.

Phase 1 writes report-only output; schema fields (liveness_status, last_verified_at)
may be added to catalog YAML in a later phase.
"""

from __future__ import annotations

import json
import logging
import random
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Iterable, Iterator, Optional
from urllib.parse import urljoin, urlparse

import requests
import typer
import yaml

from dpr.yaml_io import Loader

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENTITIES = REPO_ROOT / "data" / "entities"
DEFAULT_OUTPUT = REPO_ROOT / "dataquality" / "liveness_report.jsonl"

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}

# Connection errors that a retry will not fix: the host does not resolve or
# refuses the connection. Probing stops at the first one.
FATAL_CONNECTION_TOKENS = (
    "name or service not known",
    "nodename nor servname",
    "no address associated with hostname",
    "failed to resolve",
    "connection refused",
)

USER_AGENT = "dataportals-registry-liveness/1.0 (+https://github.com/datenoio/dataportals-registry)"


@dataclass
class ProbeResult:
    uid: str
    link: str
    liveness_status: str
    http_code: Optional[int]
    checked_at: str
    error: Optional[str] = None
    final_url: Optional[str] = None

    def to_dict(self) -> dict:
        payload = {
            "uid": self.uid,
            "link": self.link,
            "liveness_status": self.liveness_status,
            "http_code": self.http_code,
            "checked_at": self.checked_at,
        }
        if self.error:
            payload["error"] = self.error
        if self.final_url and self.final_url != self.link:
            payload["final_url"] = self.final_url
        return payload


def classify_liveness(http_code: Optional[int], error: Optional[str] = None) -> str:
    """Map HTTP response or transport error to a liveness status."""
    if error:
        lowered = error.lower()
        if any(token in lowered for token in ("timeout", "timed out", "connection refused", "name or service not known", "nodename nor servname")):
            return "dead"
        return "error"

    if http_code is None:
        return "dead"

    if 200 <= http_code < 300:
        return "live"
    if 300 <= http_code < 400:
        return "redirect"
    if http_code == 403:
        return "inconclusive"
    if http_code == 404:
        return "dead"
    if http_code >= 500:
        return "dead"
    if http_code >= 400:
        return "inconclusive"
    return "error"


def iter_catalog_records(
    entities_dir: Path,
    country: Optional[str] = None,
) -> Iterator[dict]:
    """Yield catalog records with uid and link from entity YAML files."""
    country_code = country.upper() if country else None
    for yaml_path in sorted(entities_dir.rglob("*.yaml")):
        rel_parts = yaml_path.relative_to(entities_dir).parts
        if not rel_parts:
            continue
        file_country = rel_parts[0]
        if country_code and file_country != country_code:
            continue

        with yaml_path.open("r", encoding="utf-8") as handle:
            record = yaml.load(handle, Loader=Loader)
        if not record:
            continue

        link = (record.get("link") or "").strip()
        uid = (record.get("uid") or "").strip()
        if not link or not uid:
            continue

        yield {
            "uid": uid,
            "link": link,
            "id": record.get("id"),
            "country": file_country,
        }


def probe_url(
    url: str,
    session: requests.Session,
    timeout: float = 10.0,
    retries: int = 2,
    methods: tuple[str, ...] = ("HEAD", "GET"),
    allow_redirects: bool = True,
) -> tuple[Optional[int], Optional[str], Optional[str]]:
    """
    Probe a URL with HEAD, GET fallback, retries on timeout/5xx.

    `methods` lists the HTTP methods to try in order; pass ("GET",) for a plain
    GET. With allow_redirects=False a 3xx answer is returned as is, and
    final_url is the absolute URL of its Location header.

    Returns (http_code, error_message, final_url).
    """
    last_error: Optional[str] = None
    last_code: Optional[int] = None
    final_url: Optional[str] = None
    attempts = retries + 1

    for attempt in range(attempts):
        for method in methods:
            try:
                response = session.request(
                    method,
                    url,
                    timeout=timeout,
                    allow_redirects=allow_redirects,
                )
                last_code = response.status_code
                final_url = response.url
                if not allow_redirects and 300 <= last_code < 400:
                    location = response.headers.get("Location")
                    final_url = urljoin(response.url, location) if location else None
                if last_code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
                    break
                # Some apps (GisOnline) answer HEAD with 404 and GET with 200.
                if method == "HEAD" and last_code in (404, 405):
                    continue
                return last_code, None, final_url
            except requests.exceptions.Timeout as exc:
                last_error = f"timeout: {exc}"
            except requests.exceptions.ConnectionError as exc:
                last_error = f"connection error: {exc}"
                if any(token in str(exc).lower() for token in FATAL_CONNECTION_TOKENS):
                    return last_code, last_error, final_url
            except requests.exceptions.RequestException as exc:
                last_error = str(exc)

        if last_code in RETRYABLE_STATUS_CODES and attempt < attempts - 1:
            time.sleep(0.5 * (attempt + 1))
            continue
        if last_error and attempt < attempts - 1:
            time.sleep(0.5 * (attempt + 1))
            continue
        break

    return last_code, last_error, final_url


def checked_at_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def probe_record(
    record: dict,
    session: requests.Session,
    timeout: float,
    retries: int,
    methods: tuple[str, ...] = ("HEAD", "GET"),
    allow_redirects: bool = True,
) -> ProbeResult:
    http_code, error, final_url = probe_url(
        record["link"],
        session,
        timeout=timeout,
        retries=retries,
        methods=methods,
        allow_redirects=allow_redirects,
    )
    status = classify_liveness(http_code, error)
    return ProbeResult(
        uid=record["uid"],
        link=record["link"],
        liveness_status=status,
        http_code=http_code,
        checked_at=checked_at_now(),
        error=error,
        final_url=final_url,
    )


def host_of(link: str) -> str:
    return (urlparse(link).hostname or "").lower()


def interleave_by_host(records: list[dict]) -> list[dict]:
    """Reorder records round-robin by host, so that workers rarely wait on the
    same host. Records of one host keep their relative order."""
    groups: "OrderedDict[str, list[dict]]" = OrderedDict()
    for record in records:
        groups.setdefault(host_of(record["link"]), []).append(record)
    queues = list(groups.values())
    ordered: list[dict] = []
    depth = 0
    while queues:
        queues = [queue for queue in queues if depth < len(queue)]
        ordered.extend(queue[depth] for queue in queues)
        depth += 1
    return ordered


def _new_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "*/*"})
    return session


def probe_records(
    records: Iterable[dict],
    output_path: Path,
    workers: int = 16,
    timeout: float = 10.0,
    retries: int = 2,
    delay: float = 0.0,
    progress_every: int = 1000,
    session_factory=_new_session,
    methods: tuple[str, ...] = ("HEAD", "GET"),
    allow_redirects: bool = True,
) -> list[ProbeResult]:
    """Probe records with a thread pool and append each result to output_path
    as soon as it is ready, so an interrupted run keeps a partial report.

    One request at a time goes to a host; `delay` is the pause after each probe
    of that host. Rows are written in completion order, not input order.
    """
    records = interleave_by_host(list(records))
    output_path.parent.mkdir(parents=True, exist_ok=True)

    local = threading.local()
    host_locks: dict[str, threading.Lock] = {}
    host_locks_guard = threading.Lock()

    def _host_lock(host: str) -> threading.Lock:
        with host_locks_guard:
            return host_locks.setdefault(host, threading.Lock())

    def _probe(record: dict) -> ProbeResult:
        session = getattr(local, "session", None)
        if session is None:
            session = local.session = session_factory()
        with _host_lock(host_of(record["link"])):
            result = probe_record(
                record,
                session,
                timeout=timeout,
                retries=retries,
                methods=methods,
                allow_redirects=allow_redirects,
            )
            if delay:
                time.sleep(delay)
        return result

    results: list[ProbeResult] = []
    with output_path.open("w", encoding="utf-8") as handle:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = [pool.submit(_probe, record) for record in records]
            try:
                for future in as_completed(futures):
                    result = future.result()
                    results.append(result)
                    handle.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")
                    handle.flush()
                    if progress_every and len(results) % progress_every == 0:
                        logger.info("Probed %d/%d", len(results), len(records))
            except KeyboardInterrupt:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    return results


def summarize(results: list[ProbeResult]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in results:
        counts[result.liveness_status] = counts.get(result.liveness_status, 0) + 1
    return counts


def index_yaml_by_uid(entities_dir: Path) -> dict[str, Path]:
    """Map catalog uid to YAML path."""
    index: dict[str, Path] = {}
    for yaml_path in entities_dir.rglob("*.yaml"):
        with yaml_path.open("r", encoding="utf-8") as handle:
            record = yaml.load(handle, Loader=Loader) or {}
        uid = (record.get("uid") or "").strip()
        if uid:
            index[uid] = yaml_path
    return index


def _set_yaml_scalar(text: str, key: str, value: str) -> str:
    pattern = rf"(^{key}:\s*)(\S+)(\s*)$"
    replacement = rf"\g<1>{value}\3"
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
    return updated if count else text


def apply_dead_from_report(
    report_path: Path,
    entities_dir: Path,
    dry_run: bool = True,
) -> list[dict]:
    """Mark confirmed-dead catalogs inactive. Does not apply inconclusive/error rows."""
    if not report_path.exists():
        raise FileNotFoundError(report_path)

    dead_rows = []
    with report_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            uid = (row.get("uid") or "").strip()
            if row.get("liveness_status") != "dead":
                continue
            if not uid.startswith("cdi"):
                continue
            dead_rows.append(row)

    uid_index = index_yaml_by_uid(entities_dir) if dead_rows else {}
    applied = []
    for row in dead_rows:
        path = uid_index.get(row["uid"])
        if path is None:
            applied.append({"uid": row["uid"], "action": "missing_yaml"})
            continue
        text = path.read_text(encoding="utf-8")
        record = yaml.load(text, Loader=Loader) or {}
        if record.get("status") not in {"active", "uncertain"}:
            applied.append({"uid": row["uid"], "action": "already_inactive", "path": str(path)})
            continue
        new_text = _set_yaml_scalar(text, "status", "inactive")
        if record.get("api") is True:
            new_text = _set_yaml_scalar(new_text, "api", "false")
        if record.get("api_status") in {"active", "uncertain"}:
            new_text = _set_yaml_scalar(new_text, "api_status", "inactive")
        applied.append(
            {
                "uid": row["uid"],
                "id": record.get("id"),
                "action": "would_inactivate" if dry_run else "inactivated",
                "path": str(path),
                "link": row.get("link") or record.get("link"),
            }
        )
        if not dry_run and new_text != text:
            path.write_text(new_text, encoding="utf-8")
    return applied


app = typer.Typer(
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


@app.command(help="Probe catalog URL liveness.")
def main(
    entities: Annotated[str, typer.Option("--entities", help="Entities directory")] = str(DEFAULT_ENTITIES),
    output: Annotated[str, typer.Option("--output", help="Output JSONL path")] = str(DEFAULT_OUTPUT),
    country: Annotated[
        Optional[str], typer.Option("--country", help="Limit to ISO country code (e.g. US)")
    ] = None,
    sample: Annotated[Optional[int], typer.Option("--sample", help="Probe only N random records")] = None,
    timeout: Annotated[float, typer.Option("--timeout", help="Per-request timeout seconds")] = 10.0,
    retries: Annotated[int, typer.Option("--retries", help="Retries on timeout/5xx")] = 2,
    delay: Annotated[
        float, typer.Option("--delay", help="Pause after each probe of the same host, in seconds")
    ] = 0.0,
    workers: Annotated[
        int, typer.Option("--workers", help="Parallel probes (one at a time per host)")
    ] = 16,
    seed: Annotated[int, typer.Option("--seed", help="Random seed for --sample")] = 42,
    apply_dead: Annotated[
        bool,
        typer.Option("--apply-dead", help="Mark report rows with liveness_status=dead as status: inactive"),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="With --apply-dead, print actions without writing YAML (default)"),
    ] = True,
    write: Annotated[
        bool, typer.Option("--write", help="With --apply-dead, actually write status: inactive")
    ] = False,
) -> None:
    entities_dir = Path(entities)
    output_path = Path(output)

    if apply_dead:
        dry_run = not write
        applied = apply_dead_from_report(output_path, entities_dir, dry_run=dry_run)
        typer.echo(f"{'Dry-run' if dry_run else 'Applied'} {len(applied)} dead-row actions from {output_path}")
        for item in applied:
            typer.echo(f"  {item.get('action')}: {item.get('uid')} {item.get('path', '')}")
        return

    records = list(iter_catalog_records(entities_dir, country=country))

    if sample:
        random.seed(seed)
        if sample < len(records):
            records = random.sample(records, sample)

    results = probe_records(
        records,
        output_path,
        workers=workers,
        timeout=timeout,
        retries=retries,
        delay=delay,
    )
    summary = summarize(results)
    typer.echo(f"Wrote {len(results)} results to {output_path}")
    for status, count in sorted(summary.items()):
        typer.echo(f"  {status}: {count}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app()
