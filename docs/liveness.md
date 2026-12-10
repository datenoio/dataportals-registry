# Catalog URL liveness

HTTP probes of each catalog `link`. The weekly workflow writes `dataquality/liveness_report.jsonl` as a CI artifact. A local apply step can mark confirmed-dead catalogs `status: inactive`. Schema fields such as `liveness_status` / `last_verified_at` are not on catalog YAML.

Workflow: `.github/workflows/liveness.yml` (weekly Sunday 03:00 UTC, plus `workflow_dispatch`). Script: `scripts/check_liveness.py`. Do not commit stale probe reports.

## Local run

```bash
python scripts/check_liveness.py --sample 10
python scripts/check_liveness.py --country World --delay 0.25
python scripts/check_liveness.py --workers 32 --output dataquality/liveness_report.jsonl
```

`--sample N` picks N random entity records (seed 42 by default). `--country` is an ISO code or a folder such as `World`. `--timeout` defaults to 10 seconds; `--retries` defaults to 2. A host that does not resolve or refuses the connection is not retried.

`--workers` (default 16) sets how many probes run in parallel. Only one request at a time goes to a host, and `--delay` is the pause after each probe of that host. The report is written row by row in completion order, so an interrupted run keeps the rows it finished. The weekly workflow uses `--workers 64 --delay 0.25` and uploads the report even when the job fails or times out.

## Apply dead hosts

Only `liveness_status: dead` rows with a `cdi########` UID are eligible. Timeouts classified as `error` / `inconclusive` are not applied. Confirm a sample in a browser before `--write`.

```bash
python scripts/check_liveness.py --apply-dead --dry-run
python scripts/check_liveness.py --apply-dead --write
```

`--write` sets `status: inactive` and, when present, `api: false` / `api_status: inactive`. Download the weekly GitHub Actions artifact over the local report before applying.

Do not turn this into an internet-wide scanner. It only reads `link` values already in `data/entities/`.

## GeoNetwork endpoint audit

`scripts/audit_geonetwork_endpoints.py` checks the `endpoints[]` of records with `software.id: geonetwork`, not the `link`. Many of these endpoints come from the apidetect template. On GeoNetwork 4, `openapi`, `opensearch` and `oaipmh20` often redirect anonymous users to `/signin`, and the GeoNetwork 3 search API `/srv/eng/q` answers 404 or 5xx.

```bash
python scripts/audit_geonetwork_endpoints.py probe
python scripts/audit_geonetwork_endpoints.py report
python scripts/audit_geonetwork_endpoints.py apply          # dry run
python scripts/audit_geonetwork_endpoints.py apply --write
```

`probe` sends one GET per URL with `Accept: application/xml, application/json`, verifies TLS and does not follow redirects. It probes a redirect target as a separate hop unless the target is a sign-in page. A URL that fails TLS under certifi is probed again with curl, which uses the system trust store. `report` writes `dataquality/geonetwork_endpoints_audit.csv` (one row per endpoint) and `dataquality/geonetwork_endpoints_audit.md`. `apply --write` removes only the `drop` rows and leaves the rest of each YAML file as it was. The probe drops an endpoint when it redirects to sign-in, answers 401, 404 or 410, or when `geonetwork:query` answers 5xx. It also drops `/srv/api/records` with no id that answers 400, and `csw202` that points at `/srv/api`. It keeps 403, other 5xx answers, redirect loops and unreachable hosts.

## Status values

| Status | Meaning |
|--------|---------|
| `live` | Successful HTTP response for the catalog URL |
| `redirect` | HTTP redirect to another location |
| `dead` | Persistent client error (for example 404) |
| `inconclusive` | Timeout, 5xx after retries, or TLS/network noise |
| `error` | Request failed before an HTTP status was available |

Treat `inconclusive` as a probe problem, not proof the catalog is gone. Confirm in a browser before changing `status: inactive`.

## Related

- [architecture.md](architecture.md)
- [metadata-quality.md](metadata-quality.md)
- [apidetect.md](apidetect.md)
- [releasing.md](releasing.md)
