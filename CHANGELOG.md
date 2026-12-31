# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `status: uncertain` for catalogs without recorded endpoints: 14,316 records. A filter on `status: active` no longer returns them.
- `properties.duplicate_of` (71 records) and `properties.storefront_of` (8 records).

### Changed

- Unreachable and removed catalogs are `inactive`; 13 duplicate pairs keep the official domain as the active record.
- **532** more unreachable catalogs are `inactive`: the home page and every endpoint fail from two locations (the host name does not resolve, the connection is refused, or 404/410).
- The Erasmus University Rotterdam repository (`cdi00020286`) moved to `https://eur.figshare.com`; `cdi00035506`, created for the same site by mistake, is removed.
- OAI-PMH addresses of 49 DSpace catalogs list records; 4 dead DSpace portals are `inactive`.
- Endpoints of GBIF hosted portals are limited to their own datasets.
- Rebuild dataset exports to match source YAML: **43,802** catalogs, **0** scheduled, **790** software.
- `d4science` moves from Open data portal to Scientific data repository, the type of all 3 catalogs that use it; `thredds` has subtype `protocol_or_api_server`.

### Fixed

- Software definitions: owners of `ceic`, `colectica`, `inaturalist`, `jkan`, `magda`, `opengov`, `opensdg`, and `wikibase`, and the owner country of `contao`.
- Software definitions: wrong `metadata_support` flags in 14 records. `pygeoapi` serves OGC API and STAC, not CSW, WMS, WFS, or WCS. `librecat` has an API (OAI-PMH).
- Software definitions: dead or archived repository links of `copernicusdhus`, `dkan`, `dspacecris`, `gen3`, `gravitee`, `jkan`, `mapbender`, `nyudatacatalog`, `opengeoportal`, `qgiscloud`, `scicat`, and `thredds`.
- Software definitions: licenses of `databus`, `gc2`, `geotrek`, `gisquick`, `opengeoportal`, `phaidra`, `stacbrowser`, and `statplanet` match their repositories.
- UNCTADstat (`cdi00001972`) uses `custom` instead of `datainsight`, an unrelated Veritas product for corporate files.

### Removed

- Software definition `datainsight`: no catalog uses it. The registry now has **789** software definitions.

## [1.28.0] - 2026-12-11

**GitHub Release**: [v1.28.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.28.0) - Published December 11, 2026

This release changes 543 records but adds only one. The registry now has **43,606** entities, 8 fewer than v1.27.0: 1 record added and 9 removed. Most of the work is data quality and script safety.

**If you join exports on `uid`:** 208 records have a new `uid` in this release (see *Duplicate UIDs* under Fixed). 154 uids also name different catalogs in different earlier releases (see *UIDs reused in published releases*). Join on `uid` and `id` together.

### Security

- **Safe YAML loading**: scripts parsed registry YAML with `yaml.CLoader`, which runs code from `!!python/*` tags. `validate-yaml` runs on every pull request, so a crafted catalog file could run commands. All scripts now take `Loader` and `Dumper` from `scripts/dpr/yaml_io.py` (`CSafeLoader` / `CSafeDumper`). On all 44,405 entity and software files the safe classes load and dump the same result as before. `tests/test_yaml_safety.py` fails if a script imports an unsafe loader.
- **TLS checks on by default**: `apidetect.py` and `enrich.py setstatus` no longer pass `verify=False`. To probe a catalog with an expired or self-signed certificate, pass `--insecure` (`python scripts/apidetect.py --insecure detect-single ID`). Eight scripts that never skipped TLS checks no longer silence urllib3 warnings.

### Fixed

- `enrich.py setstatus` caught `ReadTimeout` without importing it, so a timeout raised `NameError`.
- Repeated keys in dictionary literals in `constants.py`, `fix_all_priority_issues.py`, `fix_medium_issues.py`, `fix_important_issues.py` and `fix_fr_unk_subregions.py` are removed. Python kept the last value of each key, so behaviour does not change. The dropped values include two wrong subregions, `hautegaronne: FR-NAQ` and `fossurmer: FR-971`; the values that stay are `FR-OCC` and `FR-PAC`.
- Python support was documented as 3.10–3.12, but `duckdb==2.0.1` does not install on 3.10. Supported versions are now 3.11–3.13, and CI runs the tests on all three.

- **Duplicate UIDs**: 177 `uid` values were shared by 385 catalog records (up to 7 records per value). Each value now stays with one record and the other 208 records get new UIDs `cdi00043952`–`cdi00044159`, a range never used in git history. The record that keeps a value is the one added to git first; for 36 pairs added in the same commit it is the first by path, except `cdi00020014`, which stays with `w3clovportallirmmfr` as in v1.4.0. The old → new mapping is in `dataquality/uid_reassignments_2026-11-21.jsonl`.
- **UID allocator**: when the highest uid reached `cdi99999999`, `builder.py assign` wrapped around and filled numbering gaps from `cdi00000001`. A gap can be the uid of a deleted record. Now `assign` takes the next number after the highest uid in the YAML tree, the dataset exports or `data/reference/uid_high_water.yaml`, and it never fills gaps. The high-water file keeps the highest number ever assigned per prefix. Every assign path raises it after writing and never lowers it, so a uid stays retired after its record is deleted and the exports are rebuilt. It starts at `cdi: 44159` and `temp: 999999`, the highest numbers found in git history below the legacy block. `add-batch` now scans the whole `data/entities/` or `data/scheduled/` tree for used uids, not only the folders it wrote. The block `cdi99990001`–`cdi99999999` does not count as the highest uid. `techroleru` was added with `cdi99990001` in July 2026, and 9,944 records then got the numbers after it. Those records keep their uids. The next new uid is `cdi00044160`.
- **UIDs reused in published releases**: 154 uids name one catalog in an earlier release and an unrelated catalog in a later one.
  - By the release where the new catalog first appears: v1.20.0 (10), v1.21.0 (64), v1.23.0 (35) and v1.24.0 (45).
  - Example: `cdi00000467` is `wwwoffenedatenkoelnde` up to v1.8.0 and `eisecowasint` from v1.21.0.
  - Nothing is renumbered: each uid stays with its current record. When you join exports from different releases on `uid`, compare `id` as well.
  - `dataquality/uid_reuse_2026-12-08.jsonl` has one row per uid whose record `id` changed between two releases. Each row has the earlier and later `id`, `link` and release.
  - `previous_id_current_uid` gives the earlier record's uid today when that record still exists. It does for 33 of the 154.
  - `same_site` is `true` when both links are on the same host or one host is a subdomain of the other, which usually means the same catalog under a new `id`.
  - `kind` tells the rows apart. To get the 154 reused uids, filter on `kind == "reuse"`.
    - `reuse` (154): the uid moved to an unrelated catalog between v1.20.0 and v1.24.0.
    - `rename` (77): probably the same catalog under a new `id`. 58 rows are same-site. The other 19, from v1.1.0–v1.19.0, moved to a new host (`datagovmd` → `datasetgovmd`); these were checked by eye.
    - `moved` (22): from v1.1.0–v1.17.0, where the earlier record still exists under another uid (`previous_id_current_uid`).
  - Changes from the 2026-11-21 duplicate-UID fix are in `uid_reassignments_2026-11-21.jsonl` and are not repeated.
- **Repeated `uid` lines**: `wisdomdhhsnhgov.yaml` had a stray `uid: cdi00022605` line above its own `uid: cdi00022607`. PyYAML keeps the last value, so every export lists the record as `cdi00022607`. The `uid:`-line scans in `assign` and `validate-yaml` read the first line, so to them the record looked like `cdi00022605`, which was `researchrepositorywvuedu` up to v1.16.0. The stray line is removed, and `cdi00022605` stays retired. `travelbiturismodeportugalpt.yaml` had its `uid: cdi99994796` line twice, and `wwwstatcangcca.yaml` had its `api_status: active` line twice. Both copies are removed. No published value changes.
- **`validate-yaml` exit code**: schema errors now exit with code 1. Before, the command returned 1 but Typer ignored the return value, so the CI step always passed.
- **CI on `main`**: `website/static/llms.txt` and `website/static/.well-known/llms.txt` are synced with the root `llms.txt` again. `promote_scheduled.py --id` now exits with code 1 when `data/scheduled/` does not exist.
- **`apidetect.py` and sign-in pages**: GeoNetwork 4 answers anonymous requests for `/srv/v2/api-docs`, `portal.opensearch` and `oaipmh` with a redirect to a sign-in page, and that page answers 200. `apidetect.py` followed the redirect and could record the sign-in page as an endpoint. A probe now fails with error `sign-in redirect` when any hop goes to a sign-in page. `is_signin` moves to `dpr/urls.py`, so `apidetect.py` and the GeoNetwork audit share it.
- `apidetect.py` prefetch probes ignored `--insecure`. They now use the same TLS setting as the other probes.

### Added

- `ruff check` runs in CI with a narrow, bug-only rule set (`pyproject.toml`).
- Test and lint dependencies (`pytest`, `pytest-cov`, `pytest-mock`, `jsonschema`, `ruff`) move to `requirements-dev.txt`. CI installs the pinned set in `requirements.lock`.
- `validate-yaml` checks that every `uid` is unique across `data/entities/` and `data/scheduled/`, in every mode (`--file`, `--id`, `--changed` and a full run), and `tests/test_uid_uniqueness.py` checks the same for the registry data. Every mode also fails on a file that repeats a top-level key, such as two `uid:` lines. A full run checks every file under `data/entities/` and `data/scheduled/`, and the test checks the registry data.
- OpenSpec proposal `update-committed-dataset-exports`: stop tracking `full.jsonl`, `full.jsonl.zst` and `datasets.duckdb` in git, and keep them as release assets. Proposal only; nothing changes until it is approved.
- **NetAPI** (`netapicom`, CY, Data marketplace).
- `scripts/audit_geonetwork_endpoints.py` probes the `endpoints[]` of every `software.id: geonetwork` record. It verifies TLS, does not follow redirects, and treats a redirect to a sign-in page as a failure. `report` writes `dataquality/geonetwork_endpoints_audit.csv` and `.md`. `apply` deletes the dropped endpoint lines and keeps the rest of each file's formatting. `check_liveness.probe_url` and `probe_records` take `methods` and `allow_redirects`, so the audit reuses them.
- `docs/agents/contribute.md` explains how to merge duplicate records and remove records: which record stays, what to carry over, and that a removed record's `uid` is never reused. `DUPLICATE_LINK` and `DUPLICATE_LINK_NORMALIZED` in `docs/quality-rules.md` link to it.

### Changed

- **Registry counts**: **43,606** entities (**0** scheduled) across **225** country/territory folders, 8 fewer than v1.27.0: 1 record added and 9 removed. Software stays **790** platforms.
- **GeoNetwork endpoint audit** (2026-12-09): a probe of 3,982 endpoints in 714 GeoNetwork records removed 833 endpoints from 317 records.
  - Removed: 417 answered 404, 322 redirected to a sign-in page, 37 answered 5xx, 34 `csw202` entries pointed at `/srv/api` and not at a CSW GetCapabilities URL, and 23 `/srv/api/records` URLs without an id answered 400.
  - Kept: endpoints that answer 403 or other 5xx codes, redirect loops and unreachable hosts.
  - Review of the records the audit left broken (2026-12-10): 5 catalogs that moved get their new link and endpoints, 4 get endpoints that answer 200, and 9 lose an endpoint that redirects to a web page. 24 catalogs that are gone or merged into a registered catalog are now `status: inactive`.
  - 31 records with `api: true` and no endpoints now have `api: false`. For the 6 of them that are still active (maintenance, geo-block or unreachable), `api_status` is `uncertain`.
- Rapid7 Open Data is now **Rapid7 Sonar Data** (`opendatarapid7com`): link `https://sonardata.rapid7.com`, Data marketplace, coverage World. Access is commercial only.
- `sitcomunebolzanoit` was named after the Città Metropolitana di Firenze catalogue. It is now the Comune di Bolzano metadata catalogue.
- BIS Data Portal (`databisorg`) had no rights. It now has `license_id: bis-terms` (Terms of permitted use of BIS statistics, `https://data.bis.org/help/legal`), `rights_type: global` and a terms-of-service URL. Reuse is free with the BIS cited as the source; there is no named open license.
- Rebuild dataset exports to match source YAML: **43,606** catalogs, **0** scheduled, **790** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,606** rows).
- Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,606** records; **279** MEDIUM and **448** LOW findings. MEDIUM is up by 6 from v1.27.0: `SOFTWARE_EXPECTED_ENDPOINTS_MISSING_GEONETWORK` goes from 2 to 8 for the 6 active GeoNetwork records that have no working endpoint now.
- **Shared script library (`scripts/dpr/`)**, first part of the OpenSpec change `refactor-shared-script-library`:
  - `scripts/yaml_io.py` moves to `scripts/dpr/yaml_io.py`, and `scripts/url_utils.py` moves to `scripts/dpr/urls.py`. Import them as `dpr.yaml_io` and `dpr.urls`.
  - Helpers that several scripts copied now have one definition in `dpr`: `load_jsonl` and `load_csv_dict` in `dpr.jsonl`, `normalize_url` and `normalize_domain` in `dpr.urls`, `load_software_definitions` in `dpr.software`, and `get_re3data_identifier` in `dpr.re3data`.
  - `pytest.ini` sets `pythonpath = scripts`. The 21 `sys.path.insert` calls in tests and the 7 in scripts are gone.
  - `tests/test_script_library.py` fails when a module-level function is defined in two scripts (outside an allowlist of 6 names that stay duplicated for a stated reason) or when a script or test edits `sys.path`.
  - Copies that had diverged now have one implementation:
    - `infer_country_from_link` in `dpr.geo`. This is the `promote_scheduled.py` version, which infers 97.9% of registry links correctly.
    - `read_jsonl_issues` in `dpr.reports`.
    - `get_re3data_url`, `fetch_re3data_page` and `collect_re3data_identifiers` in `dpr.re3data`. `re3data_integration.py` now sends the same User-Agent as `re3data_enrichment.py`.
    - `iter_yaml_files` in `dpr.yaml_io`. It is sorted, so `apidetect.py` now processes files in a stable order.
- **Script CLI conventions.** `check_liveness.py`, `refresh_subregion_reference.py` and `update_quality_baseline.py` move from argparse to typer, and `docs_software_coverage.py` gets a typer CLI. They keep every option name, default and `-h`.
  - These five scripts, together with `remove_scheduled_duplicates.py`, no longer call `print()`. Progress and diagnostics go through `logging` to stderr, for example the `check_liveness.py` "Probed N/M" line. Results stay on stdout.
  - Differences from argparse:
    - abbreviated long options such as `--work` are rejected;
    - Ctrl-C exits with code 1 and prints `Aborted!`;
    - `docs_software_coverage.py` rejects unknown arguments.
  - `tests/test_cli_conventions.py` pins the options and output. `tests/test_script_library.py` fails when an entry point does not use typer or a script calls `print()`. The `fix_*.py` scripts are exempt until `apply-fixes` replaces them.
- `fix_important_issues.py` writes owner country names from `constants.COUNTRIES` instead of its own table. For example, it now writes `Cote d Ivoire`, not `Ivory Coast`.
- `scripts/apidetect_urlmaps_draft.py` is renamed `scripts/apidetect_urlmaps.py`. `apidetect.py` merges it into `CATALOGS_URLMAP` on every run, so it was never a draft. Its exports are renamed `EXTRA_CATALOGS_URLMAP` and `OPENDAP_URLMAP`; `NO_STANDARD_PROBE` keeps its name.
- 22 one-off scripts that no doc, test or other script referenced move to `scripts/archive/`:
  - `analyze_africa_custom`, `check_software_id`, `clear_inconsistent_license`;
  - `fix_catalog_type_directory_mismatch`, `fix_country_names`, `fix_de_unk_subregions`, `fix_fr_unk_subregions`, `fix_full_report_issues`, `fix_low_rights`;
  - `fix_owner_location_subregion_required`, `fix_owner_subregion_federal_directory_mismatch`, `fix_placeholder_title_issues`, `fix_subregion_name_id_mismatch`, `fix_subregion_unk_placeholder`, `fix_topic_schema`;
  - `migrate_metadata_support_keys`, `promote_scheduled_unknown`, `promote_unknown_geo`, `promote_unknown_scientific`;
  - `remove_incomplete_identifiers`, `remove_owner_location_macroregion`, `verify_arcgishub_dcat`.

  To run one again, move it back to `scripts/`.

### Removed

- **7 records that duplicate another record.** Endpoints, rights and metadata of each one move to the record that stays:
  - `cartesiusafricamuseumbe` → `geocatalogueafricamuseumbe`;
  - `wwwgeoportalbwde` → `metadatengeoportalbwde`;
  - `iowmetaiowdegeonetwork` → `iowmetaiowarnemuendede`;
  - `wwwgeostorarkansasgov` → `geostorarkansasgov`;
  - `cswnerc1cedaacuk` → `datasearchnercacuk`;
  - `ckanprodalmaucaredu` → `dataucaredu`;
  - `offenedatenduesseldorfde` → `opendataduesseldorfde` (one DKAN instance under two hostnames).
- **2 records that are not data catalogs**, both filed as GeoNetwork geoportals: `trackingpostjapanpostjp` (Japan Post parcel tracking) and `busconraees` (Real Academia Española dictionary).
- `scripts/fix_all_issues.py`, an older copy of `python scripts/builder.py fix`. Use `builder.py fix` instead; it runs the same `cursor-agent` loop and reports errors in more detail.
- Two helpers that nothing called: `load_jsonl_dict` (in `enrich.py` and `enrich_ai.py`) and the `builder.py` copy of `is_enrichment_issue_type`.
- `builder.py validate-typing`, the pydantic models in `scripts/cdiapi/` and `tests/test_datacatalog.py`. The models had drifted from the schema: they reported 43 errors on records that pass `validate-yaml`. The command also exited 0 on every error, and CI did not run it. `validate-yaml` (Cerberus) and `data/schemes/catalog.schema.json` remain the schema checks. `pydantic` is no longer a direct dependency; typer still installs it.

## [1.27.0] - 2026-10-15

**GitHub Release**: [v1.27.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.27.0) - Published October 15, 2026

### Added

- **290 net new catalog entries** since v1.26.0; registry source now **43,614** entities (**0** scheduled) across **225** country/territory folders. Software now **790** platforms. Of the 290, **257** are new discoveries and **33** are promotions out of the scheduled queue (the queue is now empty).
- **Indicators coverage program: 211 newly discovered indicator catalogs** (plus **23** promoted). Largest passes: United States (**50** — state school report cards and labor-market systems, plus County Health Rankings, America's Health Rankings, KFF State Health Facts, Opportunity Atlas, Eviction Lab, USAFacts, Census Business Builder, NCES DataLab, BTS TranStats, KIDS COUNT, Neighborhood Atlas, SHADAC State Health Compare, Mapping America, and Projections Central, including Guam Economic Indicators and a US Virgin Islands indicators record), Netherlands (**28**, In Zicht labour family and national sectoral dashboards), Uzbekistan (**16** regional statistics departments, the 2026 population and agricultural census, and Open Budget), Great Britain (**13** indicator-typed records inside a **32**-record sectoral pass), Spain and France (**10** each), Tanzania (**9**), Austria, Denmark, and Italy (**7** each), Kenya and Kazakhstan (**6** each), Germany, Switzerland, and Bangladesh (**5** each), Belgium and the European Union (**4** each), World (**3**: World Bank Data360 Digital, OECD Going Digital Toolkit, EFSD Sovereign Financing Database), Zambia (**3**), Finland, Cambodia, and Senegal (**2** each), and single catalogs in Brazil (Cetic.br Painel TIC), Belarus, Czechia, Nigeria (NCC Industry Statistics), Poland, Slovakia, and Ukraine.
- **European institutional catalogs** beyond the four EU indicator sites: EUIPO API Portal, WISE, ESMA Data Portal, European Industrial Emissions Portal, CORDIS, EU Financial Transparency System, ERATV, keep.eu, and Kohesio.
- **Geoportals and other catalog types** from the same coverage wave: Uzbekistan (mining, ecology, Shaffof Qurilish, Uzhydromet) plus Open Data Tashkent; Kyrgyz public cadastral map and address register; Tajikistan Geoportal; CIS Geoportal; Switzerland ASTRA road-accident dashboard; the BBSR proximity atlas; Warwickshire geoportal and **18** British local observatories stored as open-data portals where the software map assigns Esri or Experience Builder; VXSIDA public data portal (Azerbaijan; `opendata.gov.az` redirects here); Kenya marine metadata (KeMIMS) and the national wildlife database; Kazakhstan procurement and state-property registries (Goszakup, Samruk-Kazyna, Esepte, SGP).
- **NSPD Platform** (`nspdplatform`) software definition for the Rosreestr unified digital platform, with discovery and harvest fingerprints. Public instances: `nspd.gov.ru` (replacing the public cadastral map) and `cisgeo.info`.
- **33 scheduled records promoted** to verified entities: nine Indian state statistical portals and VizieR IUCAA; four Pakistan indicator portals and two Punjab geoportals; nine Russian regional budget and statistics portals, the Kursk geoportal and open-data portal, federal `budget.gov.ru`, and VizieR INASAN; Benin trade portal; Luohe municipal open data (Henan, China); APIs.is (Iceland); SAAO VizieR (South Africa).

### Changed

- Restored `properties.is_national: true` on **12** national open-data portals that a flag script had unset: Italy, Canada, Norway, Austria, Finland, Colombia, Tunisia, Estonia, New Zealand, Honduras, United Arab Emirates, and Costa Rica.
- Retagged records onto the software they run where the software map allows that catalog type: four Spanish CKAN `/dataset` sections, Latvia CSB research data (Drupal), Austria AMDC microdata (TYPO3; `Microdata catalog` added to the TYPO3 allowed types), and the Zaguan open-data collection (Invenio, retyped to Scientific data repository). e-Stat GIS and the HRB drug-treatment tables stay `custom` so they remain a geoportal and an indicators catalog. The BBSR proximity atlas is an ArcGIS Experience Builder geoportal.
- Moved EDGAR, ODIN, and EFSA from `IT/Federal/scientific/` to `EU/Federal/scientific/` and set owner and coverage to the European Union.
- Strasbourg open data now uses the canonical host `data.strasbourg.eu` (link, API, sitemap, and rights URLs). The IMA-AIM indicators record now points at the IMA Atlas databank (`ima.incijfers.be`).
- UN Data Catalog link restored to `https://undatacatalog.org` after a spam hijack, with status **inactive**. Kyrgyz NSDI (`nsdi.kg`) set **inactive**: the catalog host no longer responds and the public site serves unrelated content.
- Custom-software audit (9 October, `devdocs/custom-software-audit-2026-10.md`): `custom` is still mostly bespoke institutional apps. The note estimates 500–700 rows could be retagged onto existing software ids; this release applies only the retags named above.
- ASEAN bloc gap check and the CIS interstate-catalog review closed with no missing public catalogs.
- Dropped two duplicates found while checking the new records: a second ASEAN Centre for Biodiversity IPT (same host as the Philippines record `bkmdaseanbiodiversityorg`) and a second European Industrial Emissions Portal file (the open-data record is the keeper).
- Rebuild dataset exports to match source YAML: **43,614** catalogs, **0** scheduled, **790** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,614** rows).
- Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,614** records; **273** MEDIUM and **448** LOW findings (expected-endpoint probe gaps, missing tags and topics, plus title and `is_national` heuristic noise).

## [1.26.0] - 2026-10-06

**GitHub Release**: [v1.26.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.26.0) - Published October 6, 2026

### Added

- **11 net new catalog entries** since v1.25.0; registry source now **43,324** entities (**33** scheduled) across **225** country/territory folders. Software stays **789** platforms.
- **9 machine learning catalogs** from the ML coverage-gap program; the ML catalog type now has **100** records (was 90 at v1.25.0). Global platforms: LAION (DE, open web-scale multimodal datasets), DataComp (US, dataset benchmark program), Dynabench (US, Meta AI dynamic benchmarking), PyTorch Hub (US), ONNX Model Zoo (US), OpenVINO Model Zoo (US, Intel), Replicate (US, public model catalog). National AI registry: YZE Veri Platformu (TR, TÜBİTAK BİLGEM AI Institute open AI data platform — TCP-blocked from non-TR egress, verified via alternate fetch channel). Instance hunt: CodaLab LISN (FR, Université Paris-Saclay) — EvalAI/Codabench candidate lists probed to exhaustion (dead hosts, demo tenants, project landing pages rejected); grand-challenge hunt logged blocked pending FOFA/Censys keys.
- **1 metadata registry**: NSW Government Metadata Registry (`metadata.nsw.gov.au`, AU-NSW, Aristotle Metadata Registry with live `/api/v4/` endpoint) from the Aristotle vendor case-studies pass; the case-study list is exhausted (Potential(x) already registered, no Ireland DHLGH URL published).
- **1 open data portal**: Open Data Blend (GB, Nimble Learn) — analysis-ready UK datasets with OData API, found while sweeping GB/CA/AU for ML geography gaps (no dedicated ML catalogs exist there; UK Data Service and data.csiro.au already registered).

### Changed

- **European Language Grid Catalogue** re-typed from Data search engine to **Machine learning catalog** and moved into `EU/Federal/ml/` (it hosts language data, models and tools rather than searching external catalogs).
- Skipped as already covered: TensorFlow Hub (redirects to kaggle.com/models — Kaggle entry), Google Cloud Public Datasets (same host as the Google Cloud Marketplace Datasets record). Rejected: Cisco LRAC Codabench (demo/test tenant), codalab.org (project landing page), Graviti OpenDatasets (unreachable), OpenBayes (compute platform, no public catalog), kms.metadata.works (search behind auth redirect).
- Thin-type triage: IHSN/nada vendor list, FAIR Data Point index, api.gov.{tld} sweep, skosmos, and vocabulary-registry hunts all completed within the prior 14-day window (`hunt.py prior` blocks reruns); mwmb (MetadataWorks) tenant enumeration logged blocked — crt.sh and Cert Spotter rejected requests and the federated exchange exposes no public tenant list.
- Quality fixes on the new records: endpoints/API consistency on PyTorch Hub, YZE Veri Platformu and Open Data Blend; owner location level on YZE; coverage macroregion, Aristotle v4 API endpoint and a descriptive title on the NSW registry record.
- Rebuild dataset exports to match source YAML: **43,324** catalogs, **33** scheduled, **789** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,357** rows incl. scheduled).
- Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,324** records; **234** MEDIUM and **41** LOW findings (expected-endpoint probe gaps plus title/is_national heuristic noise).

## [1.25.0] - 2026-10-06

**GitHub Release**: [v1.25.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.25.0) - Published October 6, 2026

### Added

- **35 net new catalog entries** since v1.24.0; registry source now **43,313** entities (**33** scheduled) across **225** country/territory folders. Software now **789** platforms.
- **16 metadata / vocabulary registries**: Skosmos software definition (`skosmos`, the National Library of Finland SKOS browser) with a same-change instance hunt from the skosmos.org directory — Finto (FI), Loterre and ScolomFr (FR), Service central de législation (LU), ZBW (DE), ACDH-CH DARIAH (AT), Nasjonalbiblioteket and UB-Data UiO (NO), NALT (US), CLARIN Concept Registry (NL) — plus named-registry finds: EU Vocabularies, Library of Congress Linked Data Service (US), LOV Spain, UNESCO Thesaurus, AGROVOC Linked Data (FAO), and lobid (DE-NW, hbz; added on recheck after earlier all-egress timeouts). **10** records now tagged `skosmos`.
- **7 API catalogs**: API-katalog (NO), Postman Public API Network and RapidAPI Hub (US), APIs.guru and Public APIs (World), and the DG EMPL and DG GROW Redisstat SDMX dissemination APIs (EU webgate siblings of the registered DG COMP endpoint).
- **6 data marketplaces**: Shanghai Data Exchange and Guiyang Big Data Exchange (CN), UP42 (DE), Cboe DataShop, CME DataMine, and Microsoft Marketplace Data Products (US). Dawex definition track closed with no software id — the vendor powers private data spaces without a public tenant catalog.
- **6 indicators catalogs**: TürkmenStat (TM — official NSO site joins the existing SDG portal), ISEE-NC and ISPF Chiffres détaillés (closing the empty NC and PF indicators folders), Ember Data Explorer, Energy Institute Statistical Review of World Energy, and ODYSSEE-MURE (EU) from the energy/climate platform audit (27 of ~30 named platforms were already registered).
- **4 software definitions**: Skosmos plus API-gateway developer-portal platforms Apigee API Management (`apigee`), Kong Gateway (`kong`), and Tyk API Gateway (`tyk`) — no catalogs tagged on the gateway ids yet; software catalog now **789** platforms.

### Changed

- Reclassified **4** ontology registries from Scientific data repository to Metadata catalog and moved them into `metadata/` folders: Agroportal (FR), BioPortal (US-CA), EBI OLS (GB), CESSDA Vocabularies (NO); NIWA (NZ) marketplace → Scientific data repository; GetData Defined AI (US) ml → Data marketplace.
- Netherlands API catalog `developeroverheidnl` moved to `apis.developer.overheid.nl` and renamed Netherlands Government API Register; DG COMP Redisstat description now names its own DG (EMPL/GROW siblings registered as their own catalogs).
- Endpoint enrichment: live-verified `skosmos:rest` endpoints on the Skosmos records and BARTOC; IMF SDMX Central gained `api.imf.org` SDMX 2.1 REST and a 3.0-style structure endpoint.
- `is_national: true` on **4** NSO products: Statistics Iceland StatBank, ISEE-NC, ISPF (PF), TürkmenStat.
- FusionRegistry instance hunt closed as complete: 0 new — every public FMR deployment was already registered.
- Rebuild dataset exports to match source YAML: **43,313** catalogs, **33** scheduled, **789** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,346** rows incl. scheduled).
- Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,313** records; **234** MEDIUM and **41** LOW findings (expected-endpoint probe gaps on new records plus is_national heuristic noise).
- Docs and fingerprints: Skosmos sections in the discovery/harvest metadata guides, marketplace and API-catalog guidance in `docs/discovery-other.md` / `docs/harvest-other.md`, SKOSMOS URL-map fingerprints in `scripts/apidetect.py`, `docs/software-index.md` regenerated.

## [1.24.0] - 2026-10-04

**GitHub Release**: [v1.24.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.24.0) - Published October 6, 2026

### Added

- **217 net new catalog entries** since v1.23.0; registry source now **43,278** entities (**33** scheduled) across **225** country/territory folders. Software now **785** platforms.
- **113 scientific data repositories** from a coverage sweep across **24** countries: United States (**29**, incl. ViPR, KPMP, Ocean Observatories Initiative, EcoSIS, ISIC Archive, NHATS, World Historical Gazetteer, LawAtlas), Germany (**20**), France (**11**), Italy (**8**), Great Britain (**8**), Switzerland (**7**), Australia (**6**, incl. AusGeochem and ARDC research data commons), Japan and Denmark (**3** each), Portugal, Netherlands, and Canada (**2** each), plus single finds in AT, BE, BR, CZ, EC, HU, IN, LU, MZ, NO, RU, and SE.
- **32 new indicator catalogs** from the ODIN (Open Data Inventory) named-directory hunt on 1 October (hunt logged **33** added, 2 dupes skipped): `opendataforafrica.org` tenants for Senegal (**3**), Uganda (**2**), Cameroon, Kenya, Tanzania, and Zambia; Spanish ministry indicators (**3**); Eswatini (**2**); US Bureau of Justice Statistics portals (Crime Data Explorer, NCVS, CSAT); and further national statistical portals in AZ, BE, BO, BZ, CO, DK, EC (**2**), GE, GT, IN, MA, SL, TT, and VE.
- FAIRsharing (`fairsharingorg`, GB metadata catalog), NHS Digital (`digitalnhsuk`, GB open-data portal), and Dewey Data (`deweydataio`, US data marketplace).
- **62 net new catalog entries from four aggregator hunts (2–3 October)**. Wikidata P856 diff (+15, incl. Japan's national e-Gov Data Portal `dataegogovjp`, Brussels Open Data on the new Huwise platform, Lantmäteriet Geotorget, CTHRU Massachusetts, Museum Data Service, GEE Community Catalog; 14 aliases/migrations identified); DataCite clients dump (+21 dataset-bearing repositories: figshare tenants for HKU, Qatar National Library, Newcastle and CPUT, ESGF LLNL node, NRCan GEOSCAN, Rothamsted CKAN, RKI edoc, SEED NSW, first records for HK/QA/ZA figshare); re3data full-dump diff (+25: Kenya Open Data national portal `opendatagoke`, NIMH Data Archive, Swedish National Data Service `sndse`, European Social Survey, USDA PLANTS, Oceans 3.0, Toronto Police, Township of Langley and Saskatoon hubs, first `api/` record for MV); api.gov/developer.gov TLD sweep (+4 government developer portals: Maldives, Singapore GovTech, French Polynesia, B.C. DevHub) plus the EOSC Marketplace (`marketplaceeoscportaleu`, EU Data search engine).
- **Gravitee API Management** (`gravitee`) software definition with discovery/harvest fingerprints (`Copyright (C) 2015 The Gravitee team`); `developergovpf` retagged to it. Software catalog now **785** platforms.
- **10 geoportals from the geoportal coverage-gap program (4 October)**: six Indian state/UT portals — Jharkhand Geospatial Portal (`gisjharkhandgovin`), One Map Goa (`onemapgoagisgoagovin`), Chhattisgarh GeoCG (`cggiscgstategovin`), Nagaland GIS (`nagalandgisin`), Manipur MARSAC (`marsacmngovin`), Chandigarh GIS Utilities Map (`chandigarhmapchdgovin`) — closing six of the 17 zero-geo states (the rest are served by national platforms already registered); first **Aruba** geo records — DOW GIS Portal (`gisinfraaw`) and ROPV Zoning Plan Viewer (`ropvarubazoningplanviewer`); Burkina Faso SDG Data Hub (`sustainabledevelopmentgoalsbfdatahubhubarcgiscom`, IGB); and San Marino Mappe Online (`mappeonlinepasm`, official national cartographic ArcGIS portal).

### Changed

- Enrichment pass over **473** existing records: filled empty `tags` and `topics` with type-appropriate EU data-theme and ISO 19115 topic entries, closing all `MISSING_TAGS` (**472**) and `MISSING_TOPICS` (**473**) findings; small endpoint, `api_status`, and description corrections on a handful of further records.
- Move `datasennetconsortiumorg` from `World/` to `US/Federal/` and `portalhubmapconsortiumorg` from `US/Other/` to `US/Federal/` (both NIH-funded US consortia).
- Add `scripts/fix_country_names.py` to canonicalize `country.name` against `country.id` (`COUNTRY_NAME_ID_MISMATCH` fixer).
- BASE (base-search.net) coverage analysis (`devdocs/base-coverage-analysis.md`): all 205 BASE `Datasets`-type providers and the Dataverse / Figshare / Digital Commons Data / Radar tenants are already registered — **0** new catalogs; BASE's one unmatched "Datasets" provider (UFCAT) is an e-journal platform and out of scope.
- UN family leftover sweep (3 October): **2** catalog additions — UNODC Data Portal (`dataunodcunorg`, the main agency portal was a genuine registry gap) and OHCHR human-rights indicators dashboard (`indicatorsohchrorg`); Trade Map/UNCTADstat/ESCWA confirmed already registered; UNECE/UNRWA/CTBTO/UNFCCC portals unreachable from this network (documented, not added). Custom-review pass over **6,805** `custom` rows: **0** new software definitions (remaining stock is institutional domains and one-off installations). FAIR Data Point index blocked (SPA, no instance list; 48 FDP records already registered). Duplicate resolution: a pre-existing `dataunodcunorg` record (cdi00004423) surfaced during the IGO hunt — the newer duplicate removed, keeper kept.
- Rebuild dataset exports to match source YAML: **43,278** catalogs, **33** scheduled, **785** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,311** rows incl. scheduled).
- **`is_national` enrichment: 33 national NSDI/geoportal products flagged (4 October)** — countries with a flagged national geoportal went from **56 to 89**: GDI-DE geoportal.de (DE), Bhuvan (IN), NSDI Korea, IDEE (ES), Digital Atlas of Australia, GSI Maps (JP), Geogratis (CA), MASDAP (MW), Ina-Geoportal (ID), MyGDI Explorer (MY), IDERD (DO), Geo-01 IPDE (PA), IDE Uruguay, MITIC Paraguay, Nepal NSDI, Zambia NSDI Hub, Geonorge (NO), Dataforsyningen (DK), SNIG (PT), GUGiK geoportal.gov.pl (PL), ANCPI (RO), DGU (HR), geoportal.lt (LT), eProstor (SI), geo.be (BE), LINZ Data Service (NZ), CENIA Micka (CZ), GeoHive (IE), Land Board geoportaal (EE), GeoLatvija (LV), LMÍ gis (IS), Mappe Online (SM), plus description enrichment on 20 records so the `IS_NATIONAL_AGENCY_OR_TOPIC` heuristic agrees. CU wwwiderccu skipped (inactive since Aug 2026).
- Recategorized **PDOK** (`wwwpdoknl`, NL) and **geodata.gov.gr** (`geodatagovgr`, GR) from `opendata/` to `geo/` as Geoportals with `map_layer` content — both are national geospatial platforms miscategorized as open-data portals.
- Geoportal gap analysis and valid zeros: 16 countries verified as having **no live national geoportal** to add (IQ geo-blocked host, AO/DZ/CD/NE/SD/CM dead or brochure-only, EG NARSS dead, GH/TZ vendor slices only, TL/YE dead portals, AI internal Landfolio, GD served by regional RCIIMS, ST none, ER/TM closed states); evidence in `dataquality/hunts.jsonl` (8 hunt rows across three waves).
- Quality gate after the geoportal wave: **0** CRITICAL and **0** IMPORTANT across **43,278** records; **228** MEDIUM and **41** LOW findings (was 206/9 at the 3 October gate — rise is expected-endpoint probe gaps on new records plus is_national heuristic noise now resolved).
- Link migrations on existing records: CABI CKAN (`ckan.cabi.org` → `datarepository.cabi.org` incl. endpoints), CARD (`arpcard.mcmaster.ca` → `card.mcmaster.ca`), GeoReM (`georem.mpch-mainz.gwdg.de` → `georem.earth`), and Czech MoF (`opendatamfcrcz` → `https://data.mf.gov.cz/`).
- Quality: fixed INVALID_ID on the NIMH Data Archive record; removed **2** duplicate entries caught by identifier/link dedupe (RLP `openrlpde`, Czech MoF `datamfgovcz`); backfilled ISO 3166-2 `owner.location.subregion` and corrected macroregions on **17** subnational records; moved **3** Datasets-list records `other/` → `opendata/`; aligned `phaidraustpat` software name with the PHAIDRA definition.
- Scheduled queue review (3 October): **49 → 33** records. **13 promoted** after live probes (5 French marine/fisheries repositories — Flotte Océanographique cruises, EnvLit, Quadrige, SIH Ifremer, CATDS; VectorSurv Maps and Public Data Portal, tagged `vectorsurv`; German ODL-Info radioactivity monitoring; Kaduna State GHS digital resource; Balochistan School Education Dept; Nizhny Novgorod citizen budget; Technical Services Třeboň map portal; Open Budget Survey); **3 removed** (two bare-IP Ocean Barcode Atlas hosts violating the no-bare-IP rule, one 404 Kirov statistical DB); **33 remain scheduled** pending verification (geo-fenced RU/IN/PK/CN hosts, VizieR mirrors, and three 5xx-flaky portals incl. apis.is). Missing `macroregion`/`owner.level` backfilled on all promoted records.
- Blocked/documented hunts: BASE re-check blocked by an Anubis bot wall (consistent with the 1 October BASE coverage analysis — 0 new); uSmart closed **0** missing (old path-based tenant portals now redirect to the vendor site); five expired-and-hijacked domains documented in the hunt log (`oagr.org`, `beetlebase.org`, `openaltimetry.org`, `gudmap.org`, `undatacatalog.org`) — do not register.
- Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,254** records; total findings down from **1,269** at v1.23.0 to **215** — **206** MEDIUM (largely `SOFTWARE_EXPECTED_ENDPOINTS_MISSING_*` probe gaps: Drupal **72**, WordPress **50**, Bitrix **20**) and **9** LOW `MISSING_RIGHTS` on national portals.

## [1.23.0] - 2026-09-30

**GitHub Release**: [v1.23.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.23.0) - Published September 30, 2026

### Added

- **1,880 net new catalog entries** since v1.22.0 (1,932 added, 52 removed); registry source now **43,047** entities (**49** scheduled) across **225** country/territory folders (first Anguilla records).
- **119 software definitions** since v1.22.0; software catalog now **784** platforms (`data/software/types.yaml` is the category dictionary, not a platform).
- New catalog files are mostly geoportals (**989**), open-data portals (**451**), indicator catalogs (**227**), and scientific repositories (**161**), plus smaller API, microdata, ML, and metadata finds. Largest country additions: Russia (**451**), United States (**225**), World/IGO (**126**), Italy (**85**), France (**57**), China (**53**), Germany (**41**), Netherlands (**38**), Brazil (**36**), and Hungary (**36**).
- SilverBrowser (`silverbrowser`, **46** Hungarian municipal geoportals), SEDOO Catalogue (`sedoo`, **31** French scientific catalogs), Envista Web (`envista`, **22** water-quality indicator UIs), ErdaGIS (`erdagis`, **16**), Aphia (`aphia`, **14** WoRMS/marine taxonomy nodes), Azure API Management (`azureapim`, **12**), EPOS GLASS (`glass`, **12**), Jekyll (`jekyll`, **12**), and Gosweb (`gosweb`, **11**) software definitions with matching tenants.
- GIGWA (`gigwa`, **9**), kvwmap (`kvwmap`, **8**), CAMD-Web (`camdweb`, **8**), GISMAT (`gismat`, **8**), ReDBox (`redbox`, **7**), SARV (`sarv`, **6**), METSIS (`metsis`, **5**), Craft CMS (`craftcms`, **5**), DashGIS (`dashgis`, **5**), and Squarespace (`squarespace`, **5**) software definitions.
- BIMS (`bims`), Biodiv (`biodiv`), iSTAR (`istar`), KS Open Budget (`ksopenbudget`), Pathogens Portal Node (`nodepathogensportal`), OneGov Election Day (`onegov`), SOPORTAL (`soportal`), GeoShop (`geoshop`), Geonodo (`geonodo`), GAUSS WebGIS (`gausswebgis`), IGiS (`igis`), VLAB (`vlab`), WebGIS Cloud (`webgiscloud`), CatasIA (`catasia`), Klimadashboard Münster (`klimadashboardmuenster`), Contrataciones Abiertas (`contratacionesabiertas`), Protwis (`protwis`), and further single- or few-catalog geoportal, scientific, indicator, and open-data IDs (`geoblox`, `localgis`, `terrisoft`, `urbagis`, `dataloket`, `emndatahub`, `fusiondatabrowser`, `liverpooldruginteractions`, `mediatum`, `panelapp`, `sbsdigitalcollection`).
- CMS and portal platform definitions with no or few tagged catalogs yet: Cascade CMS (`cascadecms`), Centurion (`centurion`), Plone (`plone`), Taiwan Government Website Open Data (`twgovopendata`), Taiji Digital Public Data Open Platform (`tykyopendata`), Viavansi Open Government (`viavansi`), CBD Clearing-House (`cbdchm`), WMO OSCAR (`oscar`), Dielmo Maps (`dielmomaps`), Orhitec ERP/GIS (`erpgis`), G·GIS (`ggis`), Joruri Maps (`jorurimaps`), Mundi (`mundi`), rmDATA GeoWeb (`rmdatageoweb`), DaSCH Service Platform (`dsp`), Fairdata (`fairdata`), Index Data Keystone (`keystoneils`), High-Throughput Toolkit (`httk`), and GINES (`gines`).
- Statistical production software category and definitions for CSPro (`cspro`) and DataSHIELD (`datashield`) (OpenSpec `add-statistical-production-software`).
- `scripts/hunt.py` agent hunt loop: `prior`, `budget`, `next`, inline `--dedupe`, catalog verdict on `probe`, and `ingest` that calls `add-batch` / promote; every loop command prints a `next:` line. Documented as the always-loaded command card in `AGENTS.md`, `.cursor/rules/catalog-discovery.mdc`, and `docs/agents/discover.md` (OpenSpec `add-agent-hunt-loop`).
- Internacia country/bloc resolution task in `AGENTS.md` for turning names into ISO codes and international blocks.
- Global indicators and trade sweep (29 September): **~111 indicator catalogs** — **77** IGO/NGO global-index portals under `World/` (KOF Globalisation Index, Basel Governance indices, Tax Justice Network FSI/CTHI, Cambridge Bitcoin Electricity Consumption Index, GTED, Kiel Trade Indicator, and related) plus **34** economic-indicator finds across CH, DE, GB, US, and further countries; **50 international-trade catalogs** (UNCTAD national Trade Information Portals, trade4msmes.org directory pages, IGO trade-promotion portals); IDB **MapaInversiones** public-investment portals (**9** new tenants across CO/AR/DO/JM/HN/PY/PE plus Cali and Bogotá; `mapainversiones` software definition, **10** catalogs).
- **Gosweb mega-hunt** (29–30 September): **408** new regional and municipal open-data portals on Russia's `gosweb.gosuslugi.ru` hosting, filling **40+** `RU-*` subregion folders (largest single software-instance hunt to date; `gosweb` now tags **421** catalogs). A further **12** Russian candidates were staged in `data/scheduled/`.
- Russia follow-up hunts (29–30 September): **15** indicator catalogs, **5** microdata sources (RLMS-HSE, TrEC/HSE, FOM, Rosstat inspection statistics), **3** municipal ISOGD portals, and **3** thin-type fills (API/ML/marketplace).
- TLD sweeps (30 September): five-pass `.io` hunt (**45** catalogs via GitHub topic search, Majestic Million, Open Data Inception diff, crt.sh `*.ckan.io` tenants), `.ai` sweep (**3** catalogs, incl. the registry's first **Anguilla** record `statistics.gov.ai` — `AI` becomes the 225th country/territory folder), and a `crt.sh` `.int` enumeration (**4** IGO portals from 1,495 certificate names).
- New Zealand indicators shape hunt: **7** catalogs (Education Counts, NZ Health Survey, transport statistics, LAWA, community insights, trade dashboard, and related).
- Software definitions after 28 September: PMR2 (`pmr2`, with the CellML Model Repository), qgis2web, IDDS (`idds`), Íslandis open-data portal (`islandis`), MapaInversiones (`mapainversiones`), eazyBI (`eazybi`), WSO2 API Manager (`wso2apimanager`, incl. the Met Office API Manager), Platforma GeoCloud (`geocloud`), and Accent (`accent`).
- Software-instance hunts on 27–28 September defined a further ~40 platforms with matching tenants, incl. VectorSurv (`vectorsurv`), Vizier (`vizier`), NBIA (`nbia`), NoSketch Engine (`nosketch`, **8** tenants), OceanAtlas (`oceanatlas`), Oceans 3.0 (`oceans30`), SOLARGIS (`solargis`), SORMAS (`sormas`), Desinventar (`desinventar`), GCO (`gco`), Genesys (`genesys`), ScienceDB (`sciencedb`), SeaDataNet (`seadatanet`), SISMER (`sismer`, **5**), StatsWales (`statswales`), Idescat (`idescat`), INEBase (`inebase`), IGVT (`igvt`), X-Portal (`xportal`), Oras Digital (`orasdigital`), OutSystems (`outsystems`), LiveShop (`liveshop`), CreatorCMS (`creatorcms`), Bon Maximus (`bonmaximus`), Budeshi (`budeshi`), FPMA Tool (`fpmatool`), Boost (`boost`), BRSERS (`brsers`), Progenetix (`progenetix`), BioUML (`biouml`), ARPHA (`arpha`), Bento (`bento`, **3**), COD (`cod`), CMV (`cmv`), HugeAMP (`hugeamp`), Government Site Builder (`governmentsitebuilder`), GeoExplorer (`geoexplorer`), AH OpenData Web (`ahopendataweb`), OpenPortal (`openportal`), and OpenData Euskadi (`opendataeuskadi`).
- `scripts/fix_low_rights.py`: researched `rights.license_*` fills for national open-data portals (GODL India, KOGL Korea, and related) to close LOW `MISSING_RIGHTS` findings.
- Scheduled queue refilled to **49** YAML records (gosweb and indicator candidates pending verification); `remove_scheduled_duplicates` cleared **16** duplicates.

### Changed

- Custom-catalog and platform review retagged **771** catalogs onto a named `software.id`. Largest moves: `custom` to WordPress **199**, Drupal **197**, TYPO3 **47**, Joomla **23**, Liferay **19**, SharePoint **13**, and Shiny **11**; GeoServer to Palapa **43**; plus smaller retags onto Plone, Azure API Management, Geonodo, METSIS, SoftPro, Jekyll, Squarespace, and related IDs.
- Mark **17** catalogs inactive and **1** deprecated after liveness checks; remove three stale entity files (`elocuslibuocgr`, `iadccnrit`, `dataarcticobservingorg`).
- Extend discovery and harvest guides, `scripts/apidetect.py`, and `scripts/constants.py` for the **119** new software IDs; refresh `docs/software-index.md` and `docs/software-taxonomy.md`.
- UN family leftover sweep (3 October): **2** catalog additions — UNODC Data Portal (`dataunodcunorg`, the main agency portal was a genuine registry gap) and OHCHR human-rights indicators dashboard (`indicatorsohchrorg`); Trade Map/UNCTADstat/ESCWA confirmed already registered; UNECE/UNRWA/CTBTO/UNFCCC portals unreachable from this network (documented, not added). Custom-review pass over **6,805** `custom` rows: **0** new software definitions (remaining stock is institutional domains and one-off installations). FAIR Data Point index blocked (SPA, no instance list; 48 FDP records already registered). Duplicate resolution: a pre-existing `dataunodcunorg` record (cdi00004423) surfaced during the IGO hunt — the newer duplicate removed, keeper kept.
- Rebuild dataset exports to match source YAML: **43,047** catalogs, **49** scheduled, **784** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **43,096**).
- Scope correction (30 September, maintainer decision): **official gazettes and legal journals are out of scope** as document catalogs — removed **37** of them (EUR-Lex, UK Gazette, Spain BOE, Italy Gazzetta Ufficiale, Germany recht.bund, Denmark Retsinformation, Estonia Riigi Teataja, Switzerland Fedlex and Amtsblattportal, and ~28 further national official journals). Also removed **4** World indicator sites that are reports rather than data catalogs (Stanford AI Index, OPHI, World Happiness Report, Publish What You Fund) and **2** Pacific Data Hub staging/test endpoints (`geonode-uat`, `tds-test`).
- Enrichment pass over ~**300** existing catalogs: tags, topics, descriptions, and researched `rights.license_*` values (trade portals, Philippines, New Zealand, and Russia records).
- RU «Инвестиционная карта» review: the family is heterogeneous (Bitrix, ORBISMap, NextGIS, bespoke builds share the title), so no new software definition; retagged **2** `custom` portals onto `bitrix` (working note `devdocs/russia-investmap-review.md`).
- Country and queue reviews (29–30 September): Philippines — **7** dead hosts marked inactive; `.int` cleanup — removed the UNFCCC JI portal and the scite.ai citation tool; Oceania phase-0 hygiene; scheduled-queue triage.
- Fix MEDIUM-priority data-quality findings (commit `ee9601dd75`); add the GIGWA `apidetect` probe map and document hub-only/token-auth platforms as no-probe (commit `7fa456957c`).
- Release consistency pass (30 September): removed the schema-invalid `owner.location.macroregion` from **40** tile-server records; filled missing coverage `macroregion`/`level` on ~**430** records and central-owner `level` on **7**; set **7** verified NZ indicator entities from `scheduled` to `active`; aligned API-status fields (data.gov.ru unverified, Slovak datacube deprecated); added allowed `API Catalog`/`Data search engine` catalog types for WSO2 API Manager, Bitrix, and WordPress; documented **101** further platforms as no-probe and added a verified WSO2 API Manager devportal probe map; archived the `add-agent-hunt-loop` and `add-statistical-production-software` OpenSpec changes. Quality gate: **0** CRITICAL and **0** IMPORTANT across **43,047** records (**284** MEDIUM and **985** LOW enrichment gaps); refreshed `dataquality/baseline_counts.json`.

## [1.22.0] - 2026-09-24

**GitHub Release**: [v1.22.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.22.0) - Published September 24, 2026

### Added

- **3,997 net new catalog entries** since v1.21.0; registry source now **41,167** entities (**1** scheduled) across **224** country/territory folders.
- **179 software definitions** since v1.21.0; software catalog now **665** platforms (`data/software/types.yaml` is the category dictionary, not a platform).
- **2,054 catalog entries** and **30 software definitions** since the 19 September baseline (39,113 catalogs, 635 platforms, 2 scheduled). New files are mostly geoportals (**1,046**), open-data portals (**458**), scientific repositories (**283**), and indicator catalogs (**180**). Largest country additions: Italy (**295**), Germany (**253**), United States (**135**), Czechia (**95**), France (**87**), World/IGO (**76**), Netherlands (**67**), and Canada (**64**).
- Municipium Portale Opendata (`municipium`) software definition for Maggioli’s Italian municipal open-data module; **153** catalogs (149 new comuni plus 4 retagged from `custom`).
- BODIK ODCS (`bodikodcs`) software definition for the Kyushu ISIT hosted open-data service; retagged **143** Japanese local-government tenants from `ckan`.
- GajaMatrix GeoPortal (`gajamatrix`, **35** German municipal geoportals), Go GIS (`gogis`, **25** Latvian SunGIS tenants), CityViz (`cityviz`, **24** Canadian community-indicator sites), EKAN (`ekan`, **20**, mostly retagged from `dkan`), and R3GIS (`r3gis`, **16**) software definitions.
- SDG Index (`sdgindex`, **12**), TYPO3 (`typo3`, **12**), Lightship Works (`lightship`, **11**), PortalJS (`portaljs`, **10**), GBD WebSuite (`gbdwebsuite`, **9**), INVENT WebGIS (`inventwebgis`, **9** Albanian tenants), SmartMet Server (`smartmetserver`, **8**), Aid Management Platform (`amp`, **8**), and WebGIS Publisher (`webgispublisher`, **6**) software definitions.
- CartoMapas (`cartomapas`, **4**), SPIP (`spip`, **4**), DataPortal.AI (`dataportalai`, **4**), Contao (`contao`, **3**), Datadex (`datadex`, **3**), Epoint Big Data Open Platform (`epointopendata`, **2**), Renku (`renku`, **2**), and single-catalog definitions for MapFusion (`mapfusion`), Gobierto Datos (`gobierto`), jig.jp Open Data Platform (`jigodp`), and LinkData (`linkdata`).
- ComunWeb (`comunweb`), KUKAN (`kukan`), and PA-Online Open Data (`paonline`) software definitions; no catalogs tagged with those IDs yet.
- New catalog files on existing software IDs include OPUS (**107**: 104 German and 3 Austrian repositories), GeoNode (**81**), GeoServer (**80**), CKAN (**58**), ArcGIS Server (**54**), GISPLAN (**50**, mostly new Czech `*.gis4u.cz` / `*.tmapserver.cz` galleries, plus **17** `gis4u`), DSpace (**41**), Datasette (**31**), MapStore (**27**), ArcGIS Hub (**26**), GFMaplet (**25** Italian comuni), GeoPixel (**22** Brazilian municipalities), and **570** catalogs still on `custom`. Further instance hunts filled GeoNature, Map2Web, MapCentia GC2, Masterportal, VC Map, KaartViewer, MxSIG, GeoTrek, Avinet, MapTiler Server, and related products.
- Quality checks for nonstandard coverage levels, missing owner level, government coverage/country mismatch, retired endpoint-type aliases, excess `is_national` flags, non-canonical topics, languages, access modes, and content types, shared boilerplate descriptions, and missing rights on the official national open-data portal.
- **770 additional catalog entries** and **113 additional software definitions** since the 16 September baseline, from continuing discovery hunts (China and Australia federal hubs, Israeli regional portals, French and German municipal geoportals, US state and local catalogs, Bangladesh and Cambodia indicators, and related Global South open-data finds).
- **1,174 catalog entries** in the first post-v1.21.0 batch (1 removed); **37** software definitions in that batch. Highest-count new IDs: Map2Web (`map2web`, **258**), LDP SIT (`ldpgis`, **94**), GFMaplet (`gfmaplet`, **73**), KaartViewer (`kaartviewer`, **35**), enMapa (`enmapa`, **30**), Nexus Public Portal (`nexuspublicportal`, **21**), StatMap Earthlight (`earthlight`, **14**), KOSIS (`kosis`, **13**), GeoCentralis (`geocentralis`, **12**), Tailormap (`tailormap`, **11**), and NieuwlandGeo Onemap (`nieuwlandonemap`, **11**).
- **112** new software YAML definitions for municipal and regional Web GIS stacks (including HSLayers NG (`hslayersng`), GeoTrek (`geotrek`), Layman (`layman`), gsimaps (`gsimaps`), Kommunekart (`kommunekart`), MapMint (`mapmint`), Miramon (`miramon`), iSTSOS (`istsos`), GeoMoose (`geomoose`), and related map viewers); vendor-gallery and FOFA hunts add matching tenants.
- `scripts/hunt.py` discovery hunt toolkit: FOFA/Censys search with pagination, export-backed dedupe, bounded-concurrency probe with software fingerprints, and validated append to `dataquality/hunts.jsonl`.
- `python scripts/builder.py add-batch` JSONL manifest ingestion (export dedupe, schema validation, UID assignment); `enrich-batch` and `set-field` for schema-checked bulk and single-field updates; `assign --new` and `validate-yaml --changed` for incremental maintainer workflows; `schema-values` for allowed enum and vocabulary lookups.
- `data/reference/country_hints.yaml` hostname/title hints for `promote_scheduled.py` country inference on scheduled records missing owner country metadata.
- Map2Web (`map2web`) software definition for the map2web.eu municipal Web GIS SaaS; added **258** municipal and county geoportals across Romania (**144**), Austria (**107**), Germany (**5**), and Liechtenstein (**2**).
- LDP SIT (`ldpgis`) and GFMaplet (`gfmaplet`) software definitions for Italian municipal geoportals; retagged Drupal-tagged LDP and Maggioli STU catalogs onto the new IDs and added missing comuni (**94** and **73** catalogs).
- KaartViewer (`kaartviewer`), Tailormap (`tailormap`), NieuwlandGeo Onemap (`nieuwlandonemap`), and GeoApps (`geoapps`) software definitions for Dutch municipal Web GIS SaaS; added **61** Netherlands geoportals.
- enMapa (`enmapa`) and SITMUN (`sitmun`) software definitions for Spanish municipal map viewers; added **33** Spanish geoportals (Balearic municipalities and Catalan provincial consortia).
- Nexus Public Portal (`nexuspublicportal`) software definition for the INS Nexus municipal GIS platform; added **20** North Macedonia municipalities plus Tirana (**21** catalogs).
- StatMap Earthlight (`earthlight`) software definition for StatMap UK council map portals; added **14** London borough and UK council geoportals.
- GeoCentralis (`geocentralis`), SIGALE (`sigale`), and Geocentriq (`geocentriq`) software definitions for Québec municipal/MRC Web GIS; added **28** Canadian geoportals.
- Zeljko GIS (`zeljkogis`) and GAUSS WebCity (`gausswebcity`) software definitions for ex-Yugoslav municipal MapGuide/WebCity portals; added **9** Croatian and **7** Bosnian geoportals.
- Geo-IT GIS (`geoitgis`) software definition for the Flemish Geo-IT TouchViewer; added **8** Belgian municipal geoportals.
- DMAPS (`dmaps`) software definition for Nepali municipal GIS; added **6** Nepal geoportals.
- ScalarGIS (`scalargis`) software definition for the Portuguese municipal geoportal stack; added **6** Portugal geoportals.
- SmartGIS (`smartgis`) software definition for GEO (`geo.rs`) municipal Web GIS; retagged Topola, Subotica, and Direkcija Niš from `custom` and added further Serbian tenants (**5** catalogs).
- KOSIS (`kosis`) software definition for the Korean national statistical portal family; retagged the Korean statistical portals and the KOSIS-derived MMSIS (Myanmar), LaoSIS (Laos), and AZSTAT (Azerbaijan) systems, and added the IT-Stat portal (**13** catalogs).
- UNdata (`undata`), UN Comtrade Plus (`comtradeplus`), e-Stat (`estat`, **3** Japanese hubs), Fingertips (`fingertips`), SIDRA (`sidra`), and Our World in Data (`ourworldindata`) software definitions for national/IGO indicator platforms; remapped the matching hubs from `custom`.
- data.world (`dataworld`), Felles datakatalog (`fellesdatakatalog`, **2** Norwegian hubs), and IUDX Catalogue (`iudx`) software definitions; remapped the matching hubs from `custom`.
- DEIMS-SDR (`deims`), EPOS Data Portal (`epos`), HAL (`hal`), Kaggle (`kaggle`), Mendeley Data (`mendeleydata`), PANGAEA (`pangaea`), and USGS ScienceBase (`sciencebase`) software definitions; remapped the matching well-known repositories from `custom`.
- **93** IGO and international-organization catalogs under `World/` (UNOSAT Gaza Emergency Response Data Hub, EUROCONTROL Aviation Intelligence, IARC Global Cancer Observatory, GFCM, ICO Coffee Statistics, IOTC, and further UN/treaty-body indicator and data portals).
- AerialDataset STAC catalog (`aerialdatasetcomstac`) of commercially licensed drone scenes.
- Data Palestine (`datapalestineorg`) civic indicator/dataset platform (PCBS, World Bank, and humanitarian sources).

### Changed

- Custom-catalog and platform review retagged **504** catalogs onto a named `software.id`. Largest moves: CKAN to BODIK ODCS **143**, `custom` to Drupal **100**, WordPress **80**, Power BI **20**, Bitrix **16**, Liferay **14**, Tableau **13**, TYPO3 **12**, and SharePoint **12**; DKAN to EKAN **19**; plus smaller retags onto Shiny, Joomla, ArcGIS Hub, R3GIS, InvenioRDM, SPIP, PortalJS, Municipium, Lightship, Contao, Renku, Epoint, Qlik, Argenmap, GajaMatrix, enMapa, JKAN, and DataPortal.AI.
- Mark the Maniwa (`maniwadataeyejp`) and Misaki (`misakidataeyejp`) data.eye.jp catalogs inactive (HTTP 500 and DNS failure).
- Drop two scheduled hosts that did not answer (`geomon.geologie.ac.at`, `coo.icm.csic.es`). One Czech GISPLAN cemetery map (`hrbitovtstreboncz`) remains scheduled. Rename the Marburg-Biedenkopf geoportal file to `gismarburgbiedenkopfde` so the filename matches `id`.
- Extend discovery and harvest guides, `scripts/apidetect.py`, and `scripts/constants.py` for the **30** new software IDs.
- Remove the duplicate INSCR catalog `systemicpeaceorginscr` (same link as `wwwsystemicpeaceorg`).
- UN family leftover sweep (3 October): **2** catalog additions — UNODC Data Portal (`dataunodcunorg`, the main agency portal was a genuine registry gap) and OHCHR human-rights indicators dashboard (`indicatorsohchrorg`); Trade Map/UNCTADstat/ESCWA confirmed already registered; UNECE/UNRWA/CTBTO/UNFCCC portals unreachable from this network (documented, not added). Custom-review pass over **6,805** `custom` rows: **0** new software definitions (remaining stock is institutional domains and one-off installations). FAIR Data Point index blocked (SPA, no instance list; 48 FDP records already registered). Duplicate resolution: a pre-existing `dataunodcunorg` record (cdi00004423) surfaced during the IGO hunt — the newer duplicate removed, keeper kept.
- Rebuild dataset exports to match source YAML: **41,167** catalogs, **1** scheduled, **665** software (`full.jsonl`, `full.parquet`, and the DuckDB `catalogs` table: **41,168**).
- Quality analysis reports **0** CRITICAL and **0** IMPORTANT issues across **41,167** records (**158** MEDIUM and **53** LOW enrichment gaps). Refreshed `dataquality/baseline_counts.json`.
- Add OpenSDG `reporting-status` and `catalog` endpoints to **93** national SDG indicator catalogs.
- Custom-catalog review retagged **99** catalogs onto new or existing software IDs: LDP SIT **29**, GFMaplet **21**, KOSIS **11**, JDOP **8**, e-Stat **3**, CLLD **3**, Pathway Tools **2**, Felles datakatalog **2**, and single retags onto DEIMS-SDR, EPOS, HAL, Kaggle, Mendeley Data, PANGAEA, ScienceBase, UNdata, UN Comtrade Plus, SIDRA, Our World in Data, Fingertips, data.world, IUDX, SITMUN, VirtualLMI, SparkMap, OPortal, LocalMaps, and InterMine.
- Move Mercer County (`mapsmercercountyorg`) and Curry County (`mapscurrycountyorg`) map records from `US-MA` to the correct `US-NJ` and `US-NM` subregion folders.
- Remove the City of Burnside IntraMaps geoportal (`cobspatialt1cloudcom`).
- Reassign **27** UIDs that were invalid `cdi9999xxxx` placeholders (**11**) or regular values colliding with another record (**16**), onto the next free 8-digit `cdi` numbers.
- Extend `scripts/apidetect.py` and `scripts/constants.py` with probe maps and owner/type mappings for the **37** new software IDs; refresh discovery and harvest guides, `docs/software-index.md`, and `docs/software-taxonomy.md` to cover them.
- Regenerated dataset exports for the 19 September baseline: **39,113** catalogs, **2** scheduled, **635** platforms (`full.jsonl`: **39,115** records). Superseded by the rebuild above.
- Rework `scripts/promote_scheduled.py` with selective `--id` promotion, subregion-aware entity paths, liveness gating (`--probe`), and `review-scheduled` queue triage; document the flow in [docs/scheduled.md](docs/scheduled.md) and [docs/agents/contribute.md](docs/agents/contribute.md).
- Discovery loop now requires same-session promote, `dataquality/hunts.jsonl` completeness rows, and IGO hunt recipes ([docs/agents/improve.md](docs/agents/improve.md)).
- `check_software_expected_endpoints` skips `NO_STANDARD_PROBE` IDs. Tailormap gained `/api/app` probes; Earthlight, Nexus Public Portal, and Zeljko GIS are skip-listed as map UIs.
- Extract `scripts/url_utils.py` from `builder.py`; add `DUPLICATE_IDENTIFIER_URL_NORMALIZED`; `check_liveness.py --apply-dead` can mark confirmed-dead catalogs inactive.
- Unset `properties.is_national` on the Italian Ministry of Justice DgStat catalog; rename two Emilia-Romagna/Bergamo geoportal files so filename matches `id`.
- Drop copy-pasted `identifiers[].url` values that were shared across distinct catalogs (dataportals.org, Wikidata org/country QIDs, vendor homepages).
- Mark the former data.gov.bd, GeoNorge GeoNetwork, Marshall Islands SPREP portal, and Swiss STAC v0.9 integration endpoint inactive and remove leftover harvest URLs.
- Bump GitHub Actions to checkout/setup-python v4/v5. Ignore `.tmp_aq/` and discovery JSON scratch. One-shot country/Censys scripts moved to `scripts/archive/`.
- Archive finished OpenSpec changes (`require-software-doc-headings`, `extend-apidetect-protocol-maps`, `add-normalized-url-quality-checks`, `refactor-quality-reporting-pipeline`, `add-schema-allowed-values`, `improve-catalog-ingestion`, `add-hunt-toolkit`, `add-record-update-tooling`, `add-validation-helpers`, `improve-scheduled-promotion`, `improve-uid-assignment`); publish matching specs under `openspec/specs/`.

## [1.21.0] - 2026-09-12

**GitHub Release**: [v1.21.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.21.0) - Published September 12, 2026

### Added

- **1,904 net new catalog entries** since v1.20.0 (1,905 added, 1 recategorized); registry source now **37,170** entities (**0** scheduled) across **224** country/territory folders.
- **63 software definitions**; software catalog now **486** platforms. Highest-count new IDs: Géoclip (`geoclip`, **47**), GeoNature (`geonature`, **29**), FROST-Server (`frostserver`, **22**), MINERVA (`minerva`, **16**), Datasette (`datasette`, **14**), TerriSTORY (`terristory`, **13**), InstantAtlas (`instantatlas`, **13**), and OPENDATAENTE (`opendataente`, **13**).
- OPENDATAENTE (`opendataente`) software definition for Actainfo’s Italian municipal open-data SaaS (`/backend/api/catalog/` DCAT-AP_IT); remapped existing tenants and added missing comuni (**13** catalogs).
- Datasette (`datasette`) software definition for Simon Willison’s SQLite publisher (`/-/databases.json`, `/-/versions`); remapped the inactive calc.fi instance and staged **14** scheduled sites (**15** catalogs).
- Korp (`korp`) software definition for Språkbanken Text corpus search; remapped the Swedish hub, added Estonia, and staged further Nordic/Baltic UIs (**7** catalogs).
- DANDI Archive (`dandi`) software definition for the neurophysiology NWB archive; remapped the hub and staged EMBER and LINC (**3** catalogs).
- CEDAR Workbench (`cedar`) software definition for Stanford’s metadata-template workbench; remapped **2** catalogs.
- EvalAI (`evalai`) software definition for CloudCV’s AI-challenge platform; remapped eval.ai and staged the ITU AI for Good competition hub (**2** catalogs).
- JACQ (`jacq`), NMRShiftDB2 (`nmrshiftdb2`), Chemotion Repository (`chemotion`), CELLxGENE Discover (`cellxgene`), HydroShare (`hydroshare`), Brainlife (`brainlife`), Open Context (`opencontext`), BioDare2 (`biodare2`), TemplateFlow (`templateflow`), and Grand Challenge (`grandchallenge`) software definitions from the custom-catalog OSS review; remapped the matching `custom` hubs (one catalog each).
- Géoclip (`geoclip`) software definition for Business Geografic Géoclip Air observatories (`GC_loadCss.php`, `/geoclipair/`); remapped French, Swiss, and Belgian tenants from `custom` (**46** catalogs).
- InstantAtlas (`instantatlas`) software definition for Esri UK HTML5 atlases (`ia-min.js`); remapped German, Swiss, and UK report sites (**13** catalogs). Distinct from Esri UK Data Observatory (`esridataobservatory`).
- TerriSTORY (`terristory`) software definition for the French aGPL-v3 territorial energy/climate hubs (`terristory.fr/{region}`); remapped **13** regional catalogs from `custom`.
- MINERVA (`minerva`) software definition for LCSB SBGN pathway-map servers; remapped **16** Luxembourg and partner maps from `custom`.
- WebMain (`webmain`) software definition for Taiwan DGBAS-family `webMain.aspx` statistical query UIs; remapped existing tenants and added FOFA finds (Veterans Affairs Council, Control Yuan, Ministry of Civil Service, National Police Agency, Taipei TSIS); **12** catalogs.
- LORIS (`loris`) software definition for McGill MCIN longitudinal neuroimaging portals; remapped **7** study catalogs from `custom`.
- iMonitoring (`imonitoring`) software definition for NPO Krista Open Budget / `ifinmon.ru` portals; remapped **6** Russian regional catalogs from `custom`.
- IHK-Fachkräftemonitor (`ihkfachkraeftemonitor`) software definition for GWS multi-Land skills dashboards; remapped **5** Land tenants from `custom`.
- DUVA (`duva`) software definition for KOSIS-Gemeinschaft municipal Informationsportal; remapped **4** German city catalogs from `custom`.
- JAXI (`jaxi`) software definition for INE-ceded PC-Axis table browsers (`/jaxi/Tabla.htm`, IAEAxi, IBESTAT); remapped Aragón and Balearic tenants and added the SES crime-stats FOFA find (**3** catalogs).
- MATS (`mats`) software definition for Statistikamt Nord / Rheinland-Pfalz / Berlin-Brandenburg MATS-Datenportal; remapped **3** Land catalogs from `custom`.
- Nextstrain (`nextstrain`) software definition for pathogen phylodynamics hubs; remapped **3** catalogs from `custom`.
- Shanoir (`shanoir`) software definition for Inria Empenn medical-imaging archives; remapped **3** catalogs from `custom`.
- Health Data Center (`hdc`) software definition for Thailand MOPH `hdc.moph.go.th` warehouses; remapped the national hub and added the DMS FOFA find (**2** catalogs).
- ProteoSAFe (`proteosafe`) software definition for UCSD CCMS GNPS/MassIVE; remapped **2** catalogs from `custom`.
- CyVerse Data Commons (`cyverse`), ChecklistBank (`checklistbank`), OpenKIM (`openkim`), Materials Cloud (`materialscloud`), OpenSpending (`openspending`), Gharysh Geoportal Platform (`gharyshgeoportal`), and KAZGISA OpenLayers WebGIS (`kazgisaopenlayers`) software definitions; remapped the matching `custom` rows (one catalog each). Distinct from KAZGISA RGIS (`rgis`).
- FROST-Server (`frostserver`) software definition for Fraunhofer IOSB OGC SensorThings API servers (`/v1.1/` JSON with Things/Datastreams, or HTML `Start Page` / `FROST-Server`); added **8** public instances (Hamburg IoT, BGS, TLUBN groundwater, RIVM Samen Meten, New Mexico Bureau of Geology wells, NMED drinking water, Georgia Tech sea-level, BRGM water quality).
- DLCM (`dlcm`) software definition for the swissuniversities OAIS research-data platform; remapped Yareta and the inactive OLOS access portal from `custom`. `olos.swiss` stays `custom` (WordPress marketing homepage).
- easydb (`easydb`) software definition for Programmfabrik easydb 5 / fylr; remapped HilData and heidICON from `custom`.
- brain-GeoCMS (`braingeocms`) software definition for brain-SCC municipal GeoCMS; remapped Nordhessen and Vogelsbergkreis geoportals from `custom`.
- CodaLab Competitions (`codalab`) and Codabench (`codabench`) software definitions for the first-party ML competition hubs; remapped `competitions.codalab.org` and `www.codabench.org` from `custom`.
- DIGITAL TWIN CLOUD (`digitaltwincloud`) software definition for EGIS / NEWLAYER 3D GIS SaaS (HTML comment `DIGITAL TWIN CLOUD - NEWLAYER`, `assets/css/IDE.css`); remapped Ulsan Smart Map from `custom`.
- AddSpatial (`addspatial`) software definition for Icebound web GIS (title `AddSpatial`, `/smart/?profile=`); remapped Falkenberg municipal karta from `custom`.
- GeoNature (`geonature`), web-mapviewer (`webmapviewer`), DataHub (`datahubproject`), Hugging Face (`huggingface`), OpenAlex (`openalex`), Wikibase (`wikibase`), DBpedia Databus (`databus`), MGnify (`mgnify`), MetaboLights (`metabolights`), BioStudies (`biostudies`), Reactome (`reactome`), WikiPathways (`wikipathways`), UCSC Genome Browser (`ucscgenomebrowser`), FlyBase (`flybase`), WormBase (`wormbase`), iDigBio (`idigbio`), and iNaturalist (`inaturalist`) software definitions from the second custom-catalog OSS pass; remapped the matching `custom` rows, retagged CuGenDB to `tripal`, and added **14** French GeoNature-atlas instances from the PnX-SI named list.

### Changed

- Review the scheduled queue: **32** promoted to entities, **1** removed (UK Register of Members’ Interests Datasette, persistent HTTP 503); scheduled YAML is now **0**. Promoted groups: Datasette **13**, Korp **5**, Taiwan/India/Saudi geoportals **11**, DANDI EMBER/LINC, and EvalAI ITU AI for Good.
- Regenerated dataset exports to match source YAML: **37,170** catalogs, **0** scheduled, **486** software. Quality analysis reports **0** issues across **37,170** records.
- Custom-catalog OSS review remapped leftover catalogs onto existing IDs: WormQTL / WormQTL HD `molgenis`; LIAS / IndExs `diversityworkbench`; `ooptaari.nextgis.ru` `nextgisweb`; HUN-REN ARP search `vivo`; MassBank Human `massbank`; PlantCyc / PMN `pathwaytools`; UNITE `plutof`; Open Data by Socrata `socrata`. PolarWatch `/catalog/list.php` is inactive (the ERDDAP catalog is already registered).
- Add Datasette `/-/databases.json` and HydroShare `/hsapi/resource/` `apidetect` probes; skip CELLxGENE, Chemotion, JACQ, Korp, NMRShiftDB2, Brainlife, CEDAR, BioDare2, TemplateFlow, EvalAI, and Grand Challenge where the list API is not on the catalog link.
- Review the scheduled queue: **97** promoted to entities, **19** removed (unreachable hosts, vendor marketing pages, login walls, or not a catalog UI); scheduled YAML was **0** after that pass (discovery since then refilled **33** scheduled YAML). Rewrote **14** TerriSTORY/NISRA UIDs that had invalid 9-digit values onto the next free 8-digit `cdi` numbers.
- Refresh source YAML counts (**36,873** catalogs, **0** scheduled, **470** software). Working-tree exports still reflect the last `build` (**36,776** catalogs, **23** scheduled JSONL, **463** software).
- Fill discovery Google/Censys/FOFA query tables and harvest Keep/Drop + list-URL recipes for software IDs that had headings but thin recipes; add `documentation_url` on 34 software YAML files (and `website` for `doblesvisor`); publish `website/static/harvest-record.schema.json`; refresh working-tree record counts (36,776 catalogs, 27 scheduled YAML, 463 software).
- Count draft `apidetect` URL maps in `docs/software-index.md`; add harvest-documented relative probes (FROST-Server, GIS Open Data Portal, cBioPortal, and related IDs); translate remaining Censys discovery rows to FOFA.
- Add harvest-documented `apidetect` maps for Data Fair, QGIS Server, deegree, Micka, LKOD, Hugging Face, OpenAlex, and other hub APIs that use `absolute_url`; move software recipes that sat after `## Related` back above that heading.
- Add SuperMap iPortal, DaCHS TAP, DiVA/Dialnet OAI, Our Open Data, data eye, Databus, Reactome, and geo.admin layersConfig probes; expand leftover non-viewer harvest Keep/Drop recipes.
- Add `apidetect` URL maps for Hajk, CLLD, MINERVA, terGIS, GeoNature, Geocortex, ActiveMapGIS, Aubrey, GRIN-Global, Synapse, Yoda, DataONE, Open Data Cube, and OpenGov; remove those IDs from `NO_STANDARD_PROBE` where skip reasons were stale. Live `detect-software --action update` wrote matching endpoints onto catalogs that answered: GeoNature **28**, Geocortex **42**, OpenGov **4**, Open Data Cube **4**, DataONE **6**, Hajk **2** (`/publik/appConfig.json`). G3W-SUITE v4 public `/api/` paths 404; CLLD, MINERVA, terGIS, ActiveMapGIS, Aubrey, DataHub, GRIN-Global, Synapse, and Yoda already had the same endpoints or did not answer. Geocortex now probes only mixed-case `/Geocortex/Essentials/REST/sites?f=pjson`; GeoNature also tries `/atlas` when the catalog link is the origin.
- Add Origo `/index.json` probe (viewer config JSON) and origin cleanup so ATM Maggioli, ODWeb, DUVA, Beyond 20/20, TR32DB, and CodaLab harvest paths attach at the catalog origin. Live `action=update` wrote endpoints on Origo **18** (gallery landings Ånge and Sundsvall plus earlier viewers), ATM Maggioli **21**, Beyond 20/20 **3**, ODWeb **2**, CodaLab **1**, and DUVA **1**. Origo also reads `Origo('*.json')` from the viewer HTML, `{mapdir}/index.json` from gallery landing hrefs, and probes `/origo/index_ssl.json`. HUBzero `/resources?sortby=date` filled **8** catalogs; DGBAS Web **2**; IBIS-PH Utah **1**. Swing `/databank` and `/viewer/` filled **184** catalogs. JAXI has no anonymous list API and is on `NO_STANDARD_PROBE`.
- Add harvest-documented probes for GIN repos search, OpenDataSoft Explore 2.1, Socrata catalog v1, Junar/Drupal/DataPress/DHIS2/Knoema extras, HUBzero, DGBAS Web, Swing, and IBIS-PH; move the Galaxy `/api/libraries` recipe back under Galaxy (it had landed under Datasets lists).
- Add harvest Keep/Drop on leftover scientific, geoportal, earth-observation, biodiversity, and indicator recipes; extra probes for Stat Technology SDMX, WIS2 Box `/collections`, ESA TAP tables, RAMADDA JSON, CONTENTdm digital OAI, and Symbiota collections HTML.
- Move Keep/Drop that landed after the wrong heading (Data VAVT, Beyond 20/20) back into those recipes; add documented list GET URLs where harvest prose already named a relative path (NextGIS Web `/api/resource/`, hale»connect CSW, CoGIS REST, SuperWEB2 `/webapi/rest/v1/schema`, GIS Open Data Portal LKOD, and related IDs). Viewer one-liners still point at `harvest-viewers.md`.
- Add harvest-documented `apidetect` maps for SuperWEB2 `/webapi/rest/v1/schema`, Data Cube OWS `/collections`, CodaLab `/competitions/`, and HTML list paths already in harvest recipes (ATM Maggioli, ODWeb, SIMAI `/datasets/`, DUVA Informationsportal, Beyond 20/20 report folders, TR32DB). Skip Codabench, Goal Tracker, BRAHMS Online, and IBDC (hub/placeholder paths). Refresh source YAML counts (**467** software, **94** scheduled).
- Record remaining unmapped `software.id` values on `NO_STANDARD_PROBE` (map viewers plus BI/query UIs with no portable list API) so every named ID is mapped or skipped; CI asserts that split.
- Add Keep/Drop to leftover `harvest-viewers.md` recipes (layer/theme grain; drop tiles, print PDFs, basemaps, and login walls).
- Add Keep/Drop on leftover `harvest-geoportals.md` headings (viewer pointers plus QWC2, mviewer, Mapp Enterprise, and EliteGIS).
- Add **7** GeoViewer Online public map tenants (Huntington Park, Upland, Laguna Hills, Stanton, Moorpark, Los Alamitos, Hi-Desert Water District). CartoVista and NAZCA vendor/FOFA/crt.sh passes found no further public catalogs (Floridablanca timed out).
- Discovery and harvest guides now require a unique `## Name (`id`) {#id}` heading for every published `software.id` except `custom` (CI: `tests/test_docs_software_coverage.py`). Leftover “Other platforms” table rows were promoted to full recipes.
- Document `MISSING_CONTACT_INFO` as missing `owner.link` on active catalogs with restricted access.
- Document FOFA as the Censys alternative for catalog discovery: query translation (`title=` / `body=` / `host=` / `country=`), agent API usage, and example hunts (CKAN, OpenDataSoft, ODWeb, GeoNetwork, Dataverse, Hyrax, Tianditu, Wagmap).
- Custom-software review retagged leftover catalogs onto existing products: **5** Korean LifeMaps to `gtmap` (Gyeongju, Seongnam, Siheung, Gimpo, Gwangyang), **5** Jeolla living-information GIS to `myeongji` (Iksan, Gimje, Namwon, Jeongeup, Naju), **3** SHK city guides (`shkkbs`), **2** Berry GIS tenants (`berryict`), **2** Flood Intelligence Portal tenants (`floodintelligenceportal`), **2** ArcGIS Dashboards, **1** ArcGIS StoryMaps, and INDEC SIES to `shiny`. Indonesian `satudata.*` hostnames remain mixed stacks (Next.js, WordPress, Laravel, SI-WARTA), not a single software id.
- Second custom-software pass remapped Pohang, Wonju, and Jeonju LifeMaps to `gtmap`; Södertälje to `origo`; Sollentuna `/bios/dpwebmap/` to `dpwebmap`; Norrtälje to `mycarta`; Lund Filter Gallery to `instantapps`; and Yopal / Sabanalarga to `xiltrion`. Taiwan `webMain.aspx` stats UIs, `sdg.` hostnames, Indonesian `satudata.*`, and unnamed Korean `/map/main.do` shells stay `custom`.
- Third custom-software pass remapped leftover catalogs onto existing IDs: Düren `inkasportal`, Fulda and Darmstadt-Dieburg `kcwebgis`, Odenwaldkreis `weboffice`, Nová Paka `marushka`, Armenia and Soacha `nazca`, CARDER and Corpoboyacá `geoambiental`, and Yongin `gtmap`. Wałbrzych `gis.walbrzych.pl` stays `custom` (WebEWID-branded e-usługi hub, not Portal Mapowy).
- Fourth custom-software pass remapped leftover catalogs onto existing IDs: Drobeta and Giurgiu `avanmap`, Gulbene and Jēkabpils `pgis`, Ruapehu `infomap`, Mission Viejo `geoviewer`, Koper `3map`, Prostějov `marushka`, Uherské Hradiště `gisplan`, Forêt ouverte `igo2`, and the PHS / ScotPHO Shiny indicator apps `shiny`. PolarWatch `catalog/list.php` stays `custom` (ERDDAP is already a separate record). Bucheon and Busan LifeMaps stay `custom` (SODA probe failed).
- Fifth custom-software pass remapped leftover catalogs onto existing IDs: University of Guam Specify portal `specify`, Sir Arthur Lewis Community College Greenstone 3 library `greenstone`, and Géo Val-de-Marne `onegeosuite` (`data-theme="onegeo"`). WormQTL `molgenis.do` stays `custom` (live 403). TwinMap `{city}.twinmap.ai` open-data shells stay `custom` (Slovak od-portal template, not LKOD). MATS Länder pages stay `custom` (TYPO3 landings, not a shared app URL).
- Sixth custom-software pass remapped leftover catalogs onto existing IDs: ESIMO central and AARI/FERHRI regional nodes `esimo`, ASTRON VO `dachs` (`gavo_dc.css` / `gavo.js`), and the Finnish Cancer Registry plus Statistics Estonia labour-market apps `shiny`. UMCG research catalogue stays `custom` (live 403). `www.lovd.nl` stays `custom` (LOVD network page, not an installation).
- Seventh custom-software pass remapped leftover catalogs onto existing IDs: Neckar-Odenwald-Kreis and Hohenlohekreis `terratwin` (title `TerraTwin`, `alkis-*.js`), and the Mauritius Herbarium `brahmsonline` (title `BRAHMS: Mauritius Herbarium online`). ArVO stays `custom` (TAP host timed out). Belgian Health Data Agency catalog stays `custom` (live DataHub / `urn:li:` URNs, not MOLGENIS). BAW INGRID stays `custom` (InGrid chrome, but `ingrid` would force Geoportal). GeoFind Namibia stays `custom` (title Metadata Browser without MetadataWorks).
- Custom-catalog OSS review remapped PsychArchives to `eprints`, cBioPortal Cell Explorer to `cbioportal`, and Odisea Regional to `redatam`. BEXIS Jena and GAVO DaCHS nodes were already on those IDs. Materials Cloud Archive stays `inveniordm`.
- Second custom-catalog OSS pass remapped leftover named hubs onto new IDs (Hugging Face, OpenAlex, Wikidata/Wikibase, Databus, EMBL-EBI MGnify/MetaboLights/BioStudies, Reactome, WikiPathways, UCSC Genome Browser, FlyBase, WormBase, iDigBio Portal, iNaturalist, GeoNature-atlas, map.geo.admin.ch web-mapviewer, Belgian HDA DataHub) and CuGenDB onto existing `tripal`. `www.dbpedia.org` stays `custom` (Association WordPress homepage). MassBank Human / MB-POST, GBIF Norway Vortex CMS, DEIMS, CESSDA, Kaggle, and Open SDG hostnames stay `custom`. GeoNature-atlas URLs that timed out or 303'd (Vanoise, Pays de la Loire, SHF, LPO AURA carto, LR odonates) were not added.
- Eighth custom-software pass remapped leftover catalogs onto existing IDs: DataSud, PIGMA, and Data Grand Lyon `onegeosuite`; DatARA `prodige`; Rennes RUDI `rudi`; Tvrdošín and Nové Mesto TwinMap shells `gisopendataportal`; and the University of La Rioja research portal `dialnetcris`. UNT Data Repository stays `custom` (Aubrey host timed out).
- Ninth custom-software pass remapped leftover catalogs onto existing IDs: Lund Humanities Lab Archive `flat` (`flat_bootstrap_theme`, `/flat/oai2`); Royal Greenwich, Oxfordshire, Kingston, and Ealing `esridataobservatory` (`ia-theme`, Esri UK credit); and Oxford Brookes RADAR `openequella` (`com.equella.core`). UNT Digital Library stays `custom` (host still timed out). The Bashkortostan SIMAI demo stays `custom` (vendor placeholder, not a production portal).
- Tenth custom-software pass remapped leftover catalogs onto existing IDs: GAVO Data Center aliases `dachs` (`Server: DaCHS/2.12.2`, `gavo_dc` / `gavo.js`); SNSB DWB BioCASe pipeline `diversityworkbench`; Gaia@AIP, CARS, MUSE-Wide, RAVE, APPLAUSE, CosmoSim, and CLUES `daiquiri` (“Proudly powered by Daiquiri”); Biodiversity Exploratories `bexis2` (`/home/Start`); and eNanoMapper `ambit` (`meta name="description" content="AMBIT"`). DEB Register and CHD7 stay `custom` (live 403). GeoNature-atlas Guyane stays `custom` (no `geonature` software id). Belgian HDA DataHub stays `custom` (no `datahubproject` software id).
- Eleventh custom-software pass remapped leftover catalogs onto existing IDs: INFOMED national and Artemisa thesis catalogs `cwis` (CWIS JavaScript / `scout.wisc.edu/cwis`); and IRI/LDEO Climate Data Library `datalibrary` (title `Climate Data Library`, maproom). The IRI record was moved from Open data portal to Geoportal to match the software map. Liechtenstein `service.geo.llv.li` stays `custom` (CMS hub; GeoMapFish is `map.geo.llv.li`). `map.geo.admin.ch` stays `custom` (web-mapviewer successor, not mf-geoadmin3).
- Twelfth custom-software pass remapped leftover catalogs onto existing IDs: Nitra `gis.nitra.sk` `experiencebuilder` (iframe to `experience.arcgis.com/experience/`, live title `Experience` / `jimu-core` / `exb.ico`); 14 Czech city-domain GIS4U galleries `gis4u` (`/mapa/` apps plus `/theme/square/` and a tmapy.cz credit); and Choceň `marushka` (`/marushka/default.aspx`). NextGIS Drupal `ooptaari.nextgis.ru` stays `custom` (`/api/resource/` 404). Spanish CMS portals with mixed CKAN/Socrata/OpenDataSoft endpoint types stay `custom` (`status_show` empty). Białystok `gisbialystok.pl` stays `custom` (CMS hub linking Web AppBuilder and Portal Mapowy). Murcia `geoportal.murcia.es` stays `custom` (Drupal hub linking SITAM Experience Builder apps).
- Thirteenth custom-software pass remapped leftover catalogs onto existing IDs: Havířov and Pardubice GEOVAP MyCity galleries `marushka` (`/MarushkaPublic/default.aspx`; `/MarushkaGP4/` title `Marushka - Mapový aplikační server` / `zipped.js`); Mendel University repository `dspace` (`/server/api` reports DSpace 9.1); and Oradea `geomediawebmap` (`Intergraph.WebSolutions`, `WebClient.ashx`, `$GP`). ASEP dataset-info CMS stays `custom` (Preprints menu, not EPrints). Kadaň `/portal/` stays `custom` (`GeorealKadan` theme without `Georeal.Cards`). Trenčín `gis.tsk.sk` stays `custom` (ArcGIS Web ADF `mapviewer.jsf`, not Hub/ExB).
- Fourteenth custom-software pass remapped leftover catalogs onto existing IDs: University of Ostrava EDUO, Universitas Medan Area, and UNESP `dspace` (`/server/api` DSpace 7.6 / 10.0; DSpace 6.3 `generator` + JSPUI); Molecular Biophysics Database `inveniordm` (`generator` Invenio, `/api/records`); and Aleia, Deposita Dados, and Repo4Cat `dataverse` (`/api/info/version`). EOSC CZ National Metadata Directory stays `custom` (live InvenioRDM, but `inveniordm` cannot keep `catalog_type: Metadata catalog`). HilData stays `custom` (easydb 5, no software id).
- Fifteenth custom-software pass remapped leftover catalogs onto existing IDs: SADAR Halle `dspace` (`generator` DSpace 6.4); HCU Hamburg repOS `dspacecris` (`generator` DSpace CRIS-5.10.0); PTB OAR and Nülan UNMDP `eprints` (OAI `eprints` xmlns; `generator` EPrints 3.4.4); TUL open research data `dataverse` (`/api/info/version` 6.8); University of Wrocław repository `dlibra` (`/dlibra`); and eLTER DAR `invenio` (`generator` Invenio, `/api/records`, no InvenioRDM branding). Radboud Data Repository stays `custom` (no public Yoda landing). Lublin UP repository stays `custom` (not `/dlibra`).
- Sixteenth custom-software pass remapped leftover catalogs onto existing IDs: InDoRES `dataverse` (`/api/info/version` 6.3); Offenbach `mapbender` (`/mapbender/application/geoportal_offenbach`); Schaumburg BürgerGIS `qwc2` (`assets/css/qwc2.css`); Kronach 360° `touviamaps` (`loadTouviaMaps()`, `touvia.de` assets, vianovis copyright); and Landkreis Osnabrück WebInfo `weboffice` (`synserver`, `weboffice_modern_user.css`). Merzig-Wadern and Trier-Saarburg stay `custom` (CMS hubs linking Saarland/RLP Mapbender). Radolfzell Bürgerportal stays `custom` (CMS link to the existing VertiGIS host). Szczecin SIP stays `custom` (CMS hub; GeoNetwork is `/geonetwork`). Quetelet-Progedo stays `custom` (not NADA).
- Seventeenth custom-software pass remapped leftover catalogs onto existing IDs: SDIS 04 OpenSIS `lizmap` (`lizmapPopup` / dock CSS, `/index.php/view/`); and Géo Pays de Brest `arcgishub` (`/portal/apps/sites/` with `hub-site` / `opendata-ui`). Sondrio `?mapset=` stays `custom` (GisClient, not G3W-SUITE). Brest `/portal/home/` stays ArcGIS Enterprise Portal, not Hub. SITMUN and OpenSIS stay without new software ids (one leftover each).
- Eighteenth custom-software pass remapped leftover catalogs onto existing IDs: BAW HENRY `dspace` (`/server/api` DSpace 7.5); AERADE Cranfield `dspace` (`generator` DSpace 5.10); RWTH Publications `invenio` (JOIN2 Invenio, `/oai2d`); GALENOS `inveniordm` (`generator` InvenioRDM 12.0); Warwick WRAP `eprints` (`generator` EPrints 3.4.5); and Eisenbahn-Bundesamt GeoPortal `ingrid` (`/user/themes/ingrid/`, `ingrid.js`). BAW INGRID scientific stays `custom`. EUR library CMS stays `custom` (Dataverse mentioned, not the install). German TerraWeb stays `custom` (not Latvian `tergis`).
- Nineteenth custom-software pass remapped leftover catalogs onto existing IDs: Rice Research Repository `dspace` (`/server/api` DSpace 9.3); AuScope Data Repository `ckan` (`generator` CKAN 2.10.1, `status_show`); Lancaster datasets portal `pure` (“Powered by Elsevier Pure”); and RIT Digital Institutional Repository `elsevierdigitalcommons` (bepress Digital Commons chrome). ReDATA stays `custom` (library GitHub Pages linking `arizona.figshare.com`). Krakow UR `/dlibra` stays `custom` (Cloudflare challenge). Hull Hydra stays `custom` (redirects to the library CMS).
- Twentieth custom-software pass remapped leftover catalogs onto existing IDs: SJSU ScholarWorks `elsevierdigitalcommons` (Digital Commons / `dc-responsive`); UNAM IIEc `eprints` (`generator` EPrints 3.3.16, `/cgi/oai2`); and UNCo RDI `dspace` (`/server/api` DSpace 8.4). Claremont CCDL stays `custom` (CONTENTdm photo/manuscript library, not a dataset catalog). Stanford SDR stays `custom` (Drupal service hub). IGN `mapamuni` stays `custom` (not Argenmap).
- Twenty-first custom-software pass remapped leftover catalogs onto existing IDs: Città Metropolitana di Torino `geonetwork` (root redirects to `/geonetwork/cmto/ita/catalog.search`, live CSW); RSDI Basilicata `geonetwork` (`/geonetwork/srv/eng/catalog.search` Catalogo RSDI, live CSW); and uBibliorum `dspace` (`/server/api` DSpace 7.6.1). Liguria/Sicily/Lombardy/Veneto/Bergamo geoportal homes stay `custom` (`/geonetwork/srv` 404). UGM ETD stays `custom` (`/server/api` 404).
- Twenty-second custom-software pass remapped leftover catalogs onto existing IDs: GéoArdèche `geonetwork` (`/geonetwork/srv/eng/catalog.search`, 143 local records, live CSW); Atmo Nouvelle-Aquitaine `geonetwork` (branded `catalog.search`, live CSW); and Observatorio Medioambiental La Plata `ckan` (`generator` CKAN 2.7.3, live `status_show`). UBA Sociales stays `custom` (Omeka Classic `/items/browse`, not Omeka S and not Dataverse). Yareta stays `custom` (DLCM OAI, no software id). University of Macau Scholars stays `custom` (CSpace). SIG Cévennes `/index.php/view/` stays `custom` (CMS homepage, not Lizmap).
- Twenty-third custom-software pass remapped leftover catalogs onto existing IDs: Bloemendaal `arcgishub` (`hubcdn.arcgis.com/opendata-ui`, live `/api/search/v1` and DCAT-US feed); and Lille Métropole `geonetwork` (`gn_search_georchestra` `catalog.search`, live CSW). Ulm Daten stays `custom` (`/mapapps/` viewer, but `mapapps` would force Geoportal). Nordhessen and Vogelsberg stay `custom` (brain-SCC GeoCMS; no software id). Gera stays `custom` (GajaMatrix viewer; the vendor GeoNetwork catalog is already tagged). Spanish `/dataset` CMS portals stay `custom` (`status_show` 403/timeout).
- Twenty-fourth custom-software pass remapped leftover catalogs onto existing IDs: Knowledge@UChicago `inveniordm` (`generator` InvenioRDM 13.1, live `/api/records`); UCL Discovery, NERC Open Research Archive, LSE Research Online, and LSHTM Research Online `eprints` (`generator` EPrints 3.4.x, live `/cgi/oai2`); and Surrey Research Insight `esploro` (`/esploro/` after the old EPrints host redirected). EPA Maps GIS stays `custom` (maps landing; GeoNetwork is `/geonetwork` and is not this record). IDEE geoportal stays `custom` (CODSI GeoNetwork is already tagged). Italian Municipium “Portale Opendata” stays `custom` (civic CMS, not `atmmaggioli`). Goobi viewer digital libraries stay `custom` (heritage collections, no software id). `datarepository.stat.unipd.it` stays `custom` (Dataverse-like title without `/api/info/version`). INAIL open data stays `custom` (HTML “ckan”, `status_show` 503).
- Twenty-fifth custom-software pass remapped leftover catalogs onto existing IDs: UAL Research Online `eprints` (`generator` EPrints 3.4.5, live `/cgi/oai2`); GlobeData `dataverse` (`/api/info/version` 6.10.1); BBAW edoc `opus` (`Opus-Version` 4.8, OAI Identify `Opus4 BBAW Instance`); and WU Vienna Research `pure` (“Angetrieben von Pure”). Recode UCC stays `custom` (connection reset). EPA SAFER stays `custom` (captive-portal redirect). heidICON stays `custom` (easydb 5, no software id). Atlanta University Center RADAR stays `custom` (homepage 403).
- Twenty-sixth custom-software pass found no further remaps onto existing IDs. NIRD Research Data Archive stays `custom` (`og:url` mentions a CKAN test host, `status_show` 404). Leftover Spanish IDE hubs stay `custom` (`/geonetwork/srv` 404). Aurich and Worms stay `custom` (shared WAF `cmd=wafdownload` chrome; only two leftovers, no software id). SciLifeLab data hub stays `custom` (Hugo, not Figshare). FRDR, PutraRepo (timeout), Southampton Open Data (Incapsula), and Schaffhausen `data.sh.ch` (not uData `/api/1/datasets/`) stay `custom`.

- Stop publishing uncompressed `data/datasets/catalogs.jsonl` (too large for GitHub). `python scripts/builder.py build` still builds it as a temporary merge input, then keeps only `catalogs.jsonl.zst`.

### Removed

- **1** record path relative to v1.20.0: IRI Climate Data Library moved from `opendata/` to `geo/` (`iridlldeocolumbiaedu`).

## [1.20.0] - 2026-09-08

**GitHub Release**: [v1.20.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.20.0) - Published September 8, 2026

### Added

- **5,450 net new catalog entries** since v1.19.0 (5,583 added, 133 removed); registry source now **35,266** entities (**0** scheduled) across **224** country/territory folders (added Curaçao `CW` and Wallis and Futuna `WF`).
- **57 software definitions**; software catalog now **423** platforms. Highest-count new IDs: WebEWID (`webewid`, **66**), DaCHS (`dachs`, **33**), Argenmap (`argenmap`, **16**), Dialnet CRIS (`dialnetcris`, **13**), ArcGIS Dashboards (`arcgisdashboards`, **11**), BEXIS2 (`bexis2`, **11**), Esri UK Data Observatory (`esridataobservatory`, **10**), and Specify Web Portal (`specify`, **10**).
- WebEWID (`webewid`) software definition for GEOMATYKA-KRAKÓW EWID 2007 Portal Mapowy; **66** Polish municipal cadastral geoportals.
- DaCHS (`dachs`) software definition for the GAVO Data Center Helper Suite (Virtual Observatory); **33** astronomical data centers.
- Argenmap (`argenmap`) software definition for IGN Argentina’s open-source Leaflet viewer; **16** Argentine geoportals.
- Dialnet CRIS (`dialnetcris`) software definition for Fundación Dialnet hosted research-information portals; **13** Spanish institutional catalogs.
- ArcGIS Dashboards (`arcgisdashboards`) software definition for Esri `/apps/dashboards/{item-id}`; **11** geoportals. Distinct from Hub, Experience Builder, Web AppBuilder, and Instant Apps.
- BEXIS2 (`bexis2`) software definition for Friedrich Schiller University Jena research-data management; **11** German scientific repositories.
- Esri UK Data Observatory (`esridataobservatory`) software definition for InstantAtlas Data Observatory WordPress tenants; **10** UK local-information catalogs.
- Specify Web Portal (`specify`) software definition for Specify Collections Consortium public collection portals; **10** biodiversity catalogs.
- MOLGENIS (`molgenis`) software definition for the EMX2 FAIR scientific data platform; **8** catalogs.
- VIVO (`vivo`) software definition for the LYRASIS semantic research-discovery platform; **6** catalogs.
- GeoViewer Online (`geoviewer`) software definition for Nobel Systems `geoviewer.io`; **4** catalogs.
- Sputnik Web (`sputnikweb`) software definition for Geoscan 3D/raster publishing; **4** Russian geoportals.
- AMBIT (`ambit`) software definition for OpenTox / eNanoMapper cheminformatics; **4** catalogs.
- Daiquiri (`daiquiri`) software definition for IVOA TAP scientific-database websites; **4** catalogs.
- Diversity Workbench (`diversityworkbench`) software definition for SNSB bio- and geodiversity modules; **4** catalogs.
- OPeNDAP Hyrax (`opendaphyrax`) software definition for the OPeNDAP 4 data server (OLFS + BES); **4** catalogs. Distinct from generic OPeNDAP and older Hyrax IDs.
- dpWebmap (`dpwebmap`) software definition for Digpro `/bios/dpwebmap/`; **3** catalogs.
- IGO2 (`igo2`) software definition for Quebec Open GIS Infrastructure 2.0; **3** catalogs.
- InfoMap (`infomap`) software definition for Emtel New Zealand `*.infomap.co.nz`; **3** catalogs.
- pGIS (`pgis`) software definition for TOPODATI Latvian `*.pgis.lv`; **3** catalogs.
- PRODIGE (`prodige`) software definition for the ADULLACT multi-partner SDI; **3** catalogs.
- ArcGIS StoryMaps (`arcgisstorymaps`) software definition for Esri `storymaps.arcgis.com`; **2** catalogs.
- Geoambiental (`geoambiental`) software definition for SIGMA Ingeniería Colombian environmental GIS; **2** catalogs.
- GT Map (`gtmap`) software definition for V&G Korean LifeMap / SODA; **2** catalogs.
- OneGeo Suite (`onegeosuite`) software definition for Neogeo Explorer/portal stacks; **2** catalogs.
- Terratwin (`terratwin`) software definition for German municipal ArcGIS digital-twin geoportals; **2** catalogs.
- Xiltrion (`xiltrion`) software definition for Dataxil multipurpose-cadastre viewers; **2** catalogs.
- Aubrey (`aubrey`) software definition for UNT Libraries digital-collection access (UNT Digital Library / Portal to Texas History); **2** catalogs.
- openEQUELLA (`openequella`) software definition for Edalex digital repositories; **2** catalogs.
- 3MAP (`3map`) software definition for 3 PORT IT 3OIS municipal GIS (`3-port.si`); **1** catalog.
- AvanMap (`avanmap`), Berry GIS (`berryict`), Geocad System Enterprise Edition (`geocadgsee`), inkasPortal (`inkasportal`), KC WebGIS (`kcwebgis`), and CWIS (`cwis`) software definitions (one catalog each).
- Software definitions from custom-catalog reviews (instance hunts pending or still tagged `custom` / another ID): CartoVista (`cartovista`), CGI WebGIS / Facta WebGIS (`factawebgis`), Flood Intelligence Portal (`floodintelligenceportal`), GIS4U (`gis4u`; T-MAPY `/mapa/` tenants currently counted under `gisplan`), Myeongji WebGIS (`myeongji`), NAZCA (`nazca`), SHK Kent Bilgi Sistemi (`shkkbs`), VB GIS (`vbgis`), Microsoft Power BI (`powerbi`), Qlik Sense (`qlik`), Microsoft SharePoint (`sharepoint`), R Shiny (`shiny`), Tableau (`tableau`), GIS Open Data Portal (`gisopendataportal`), RUDI (`rudi`), SIMAI Open Data Portal (`simaiopendata`), BRAHMS Online (`brahmsonline`), ESIMO (`esimo`), FLAT (`flat`), Greenstone (`greenstone`), and LOVD (`lovd`).
- **1,802** Polish Geo-System e-mapa.net (`emapa`) municipal geoportals (e-mapa.net now **1,927**).
- **288** GISPLAN, **244** GisOnline, **121** Mapotip, and **116** Geoportál GEPRO catalogs (mostly Czech municipal GIS, including GIS4U-branded tenants still tagged `gisplan`).
- **162** Slovak mOBEC and **115** Geodeticca WEB GIS municipal geoportals.
- **133** Italian GisMaster comune catalogs and **31** PAGIS / GeneGIS tenants.
- **122** GeoMapFish geoportals (mostly Swiss cantonal/municipal).
- **94** Brazilian CTMGEO SigWEB cadastral catalogs.
- **84** Japanese WagMap geoportals plus further SonicWeb and ALANDIS+ tenants.
- **70** GBIF platform catalogs, **66** Elsevier Digital Commons repositories, **64** THREDDS scientific data servers, **61** SeaSketch project maps, **53** Croatian DABAR institutional repositories, **53** IsiGéo, **44** ArcGIS Instant Apps, **37** NetGIS Server, and **36** Knoema indicator catalogs.
- **24** ERDDAP scientific endpoints and **12** Nesstar microdata catalogs (recategorized from `opendata/` / `indicators/` into `scientific/` and `microdata/`).
- **20** Conduent HCI and **17** Axiom Portal catalogs (US).
- **22** German NOLIS and **20** touvia.MAPS geoportals.
- Russian open-data and geoportal coverage (**149** catalogs), including Bitrix, WordPress, NextGIS Web, and Sputnik Web tenants.
- Curaçao SeaSketch and CBS indicator catalogs; Wallis and Futuna SPC PopGIS.

### Changed

- Discovery and harvest guides (viewers, scientific-domain, open data, geoportals, indicators) plus `docs/software-index.md` now cover the new software IDs.
- Regenerated dataset exports to match source YAML: **35,266** catalogs, **0** scheduled, **423** software.
- Recategorized THREDDS and ERDDAP endpoints from `opendata/` into `scientific/`, and Nesstar catalogs into `microdata/`.
- Metadata and status repairs on existing records (including Ukrainian open-data portals and several federal geoportals).

### Removed

- **133** records relative to v1.19.0. Most are path recategorization (THREDDS/ERDDAP/Nesstar moved to `scientific/` or `microdata/`). Dropped as unreachable or out of scope: dead US ArcGIS Server / Hub directories (NCE, USGS EDC International, DOJ ESP, Grand Canyon, CDC OneMap, NPS, TPL GIS `server5`/`server6`, Northeast Ocean Data, Marin, Orange County, GeoSL, Grand County, NECCOG, Niles, Integrity GIS image servers, NCDCR, Rockwall, ORCity maps), Esri Press books Hub, FRED (St. Louis Fed), PNDB OpenDataSoft, IPUMS CDOH (coverage kept on the international IPUMS microdata record), generic dataX.io country sites (Argentina, Chile, Colombia, Peru, Data USA), AWS Open Data Registry, Data Chile / Lixandria, Recap platforms, CMEMS viewer slices, and several duplicate THREDDS/ERDDAP adaptor URLs.

## [1.19.0] - 2026-09-03

**GitHub Release**: [v1.19.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.19.0) - Published September 3, 2026

### Added

- **4,823 net new catalog entries** since v1.18.0 (4,836 added, 13 removed); registry source now **29,816** entities (**0** scheduled) across **222** country/territory folders (added Bermuda `BM`, French Polynesia `PF`, and Réunion `RE`).
- **84 software definitions**; software catalog now **366** platforms. Highest-count new IDs: ArcGIS Experience Builder (`experiencebuilder`, **193**), Mapotip (`mapotip`, **137**), GisMaster (`gismaster`, **135**), GISPLAN (`gisplan`, **128**), ArcGIS Web AppBuilder (`webappbuilder`, **114**), IntraMaps Public (`intramaps`, **107**), SonicWeb (`sonicweb`, **105**), Geoportál GEPRO (`gepro`, **99**), KOVGIS EVALD (`evald`, **80**), Pozi (`pozi`, **78**), ALANDIS+ (`alandis`, **76**), and GeoMedia SmartClient Public Maps (`publicmaps`, **69**).
- IntraMaps Public (`intramaps`) software definition for TechnologyOne Spatial municipal GIS (`/intramaps90/`, `{council}.spatial.t1cloud.com`); **107** catalogs (**99** Australian councils, **8** New Zealand).
- SonicWeb (`sonicweb`) software definition for Kokusai Kogyo `{slug}` public WebGIS on `www.sonicweb-asp.jp`; **105** Japanese prefecture and municipal geoportals.
- KOVGIS EVALD (`evald`) software definition for EOMAP / Geodata Arendus Estonian municipal GIS (`evald.ee/{slug}/`); **80** local-government geoportals.
- ALANDIS+ (`alandis`) software definition for Asia Air Survey hosted public WebGIS (`webgis.alandis.jp/{tenant}/`); **76** Japanese geoportals.
- GeoMedia SmartClient Public Maps (`publicmaps`) software definition for GIS Quadrat `publicmaps.gisquadrat.com/BP/WEPM.aspx`; **69** Austrian municipal geoportals. Distinct from GIS Quadrat ERDAS APOLLO on `apollo.gisquadrat.com`.
- p.mapper (`pmapper`) software definition for the MapServer PHP frontend (`/pmapper-4.2.0/`, `{city}.geo-portale.it`); **50** Italian geoportals.
- SeaSketch (`seasketch`) software definition for UCSB/NCEAS marine spatial planning (`www.seasketch.org/{project}/app`); **49** project map portals.
- Conduent Healthy Communities Institute (`hci`) software definition for US community-health indicator dashboards; **48** county and collaborative sites.
- MapGuide (`mapguide`) software definition for Autodesk MapGuide Open Source / Enterprise; **45** catalogs (mostly Canadian municipal community maps).
- Geodeticca WEB GIS (`geodeticca`) software definition for GEODETICCA VISION `gis.{city}.sk`; **44** Slovak municipal clients.
- MAP+ (`mapplus`) software definition for TYDAC AG modular WebGIS; **33** Swiss and German geoportals.
- Spectrum Spatial Analyst (`spectrumspatial`) software definition for Precisely / MapInfo `/connect/analyst/` (successor to Exponare); **27** council and regional catalogs.
- GDi Visios (`gdivisios`) software definition for GDi Ensemble (formerly LOCALIS) Web GIS; **26** Croatian municipal viewers.
- PAGIS (`genegis`) software definition for GeneGIS GI hosted municipal SIT; **25** Italian comune catalogs.
- ISY Map (`isymap`) software definition for Norconsult Digital municipal GIS (GeoInnsyn); **25** Norwegian kartinnsyn portals.
- touvia.MAPS (`touviamaps`) software definition for vianovis municipal GIS (`vianovis.net/{tenant}/`); **25** German geoportals.
- VC Map (`vcmap`) software definition for Virtual City Systems `html.vcs-ui` 2D/3D viewers; **24** German digital-twin and 3D-city catalogs.
- DABAR (`dabar`) software definition for Croatia’s national multi-tenant IR platform (SRCE); **22** institutional repositories.
- Gen3 (`gen3`) software definition for the University of Chicago CTDS data-commons platform; **22** US biomedical data commons.
- Geopixel Cidades (`geopixel`) software definition for Brazilian municipal geointelligence SaaS; **22** GeoPortal catalogs.
- INGRADA online (`ingrada`) software definition for Softplan `Softplan.Ingrada.Mobile` BürgerGIS; **22** German municipal viewers.
- EnviMAP (`envimap`) software definition for Envirosense Hungary municipal zoning GIS; **19** Hungarian geoportals.
- Geolonia スマートマップ (`geoloniagis`) software definition for Digital Agency model-spec public WebGIS; **18** Japanese geoportals.
- K5 MapServer (`k5mapserver`) software definition for MK Consult `{muni}.k5mapserver.cz`; **18** Czech municipal geoportals.
- Origo (`origo`) software definition for Origosamverkan OpenLayers municipal viewers (`origo.min.js`); **18** Swedish kommunkartor. Retagged Umeåkartan from `custom` to `mapguide`.
- SmartMap (`smartmap`) software definition for hosted Kazakh district investment geoportals; **18** catalogs.
- ATM Maggioli (`atmmaggioli`) software definition for Spanish municipal Portal de Transparencia `/transparencia/datos/catalogo`; **17** Canary Islands and municipal open-data catalogs.
- DGBAS Web (`dgbasweb`) software definition for Taiwan local-government statistical query platforms; **17** county/city indicator catalogs.
- GeDA-Public (`geogeo`) software definition for Nakano AI System `geogeo.jp` resident GIS; **17** Japanese geoportals.
- Palapa (`palapa`) software definition for Badan Informasi Geospasial simpul jaringan geoportals; **17** Indonesian ministry/province/kabupaten catalogs.
- GIS Cloud (`giscloud`) software definition for `{city}.giscloud.com` hosted GIS; **16** catalogs (Canada, US, and others).
- SIT WebGis (`sitwebgis`) software definition for SIT Servizi `webgis.sit-puglia.it/{comune}/`; **16** Puglia comune catalogs. Distinct from Regione Puglia GeoNetwork on `repertorio.sit.puglia.it`.
- Avinet Adaptive (`avinet`) software definition for Norwegian Webatlas thematic maps (`a3.avinet.no`); **15** catalogs.
- Georeal (`georeal`) software definition for GEOREAL Czech kraj DTM/geoportal CMS (`/portal/Georeal.Cards`); **15** kraj geoportals.
- mOBEC (`mobec`) software definition for T-MAPY `mobec.sk/{slug}` municipal map portals; **15** Slovak city catalogs.
- LocalMaps (`localmaps`) software definition for Eagle Technology New Zealand council GIS; **13** regional/city map portals.
- MRF Web Map (`mrf`) software definition for MRF Geosystems `{county}.mrf.com` municipal GIS; **11** Alberta catalogs.
- Cancer-Rates.info (`cancerrates`) software definition for Kentucky Cancer Registry multi-tenant query sites; **10** US/NAACCR indicator catalogs.
- IBDC (`ibdc`) software definition for the Indian Biological Data Centre; **10** national biological-data archives.
- MuniSight (`munisight`) software definition for Catalis GIS WebMap `web.munisight.com/{Tenant}`; **10** Alberta/Saskatchewan catalogs.
- SOFTPRO (`softpro`) software definition for Ukrainian Містобудівний кадастр GIS; **10** city MBK geoportals.
- terGIS (`tergis`) software definition for METRUM / TOPO DATI `{tenant}.tergis.lv`; **10** Latvian territorial-planning catalogs.
- Weave (`weave`) software definition for Cohga municipal HTML5 GIS (title Weave Map); **9** Australian catalogs.
- Pozi (`pozi`) software definition for Australian `{council}.pozi.com` web GIS (title Pozi Web Map); **78** council catalogs.
- ArcGIS Instant Apps (`instantapps`) software definition for Esri `/apps/instant/{template}/?appid=` template apps; **34** geoportals.
- JMap (`jmap`) software definition for K2 Geospatial JMap Web / JMap NG; **8** Canadian geoportals.
- CommunityView (`communityview`) software definition for Digital Map Products `VECommunityView` municipal GIS; **7** catalogs (California plus Clarkston GA).
- MS-GIS (`msgis`) software definition for Lower Austria `{city}.msgis.net` GeoInformation viewers; remapped **3** geoportals from `custom`.
- OVIE (`ovie`) software definition for INEGI Oficina Virtual de Información Económica OpenLayers viewers; **8** Mexican geoportals.
- MxSIG (`mxsig`) software definition for INEGI Mapa Digital de México V6 (`/mdm6/`, `/mxsig2/`); **5** Mexican geoportals.
- TR32DB (`tr32db`) software definition for the University of Cologne CRC research-data platform; remapped TR32DB, CRC1211DB, and TRR228DB from `custom` (CRC806DB stays `custom`).
- eKMap Cloud (`ekmap`) software definition for eKGIS Vietnamese planning GIS; **6** `quyhoach.*.gov.vn` catalogs. Hanoi city `quyhoach.hanoi.gov.vn` stays `custom` (Next.js, not eKMap).
- KAZGISA RGIS (`rgis`) software definition for Kazakhstani akimat `{host}/map/` Angular Leaflet viewers; **5** catalogs. Atyrau `eatyrau.kz` stays `custom` (older OpenLayers KAZGISA stack).
- Exponare (`exponare`) software definition for MapInfo / Pitney Bowes `/exponare/RestPublicApplication.aspx`; **2** Australian catalogs (Willoughby, Somerset). Later tenants use Spectrum Spatial Analyst.
- SIGimWeb (`sigimweb`) software definition for Indixio SIGim Web Quebec municipal GIS; remapped **3** geoportals from `custom`.
- CG WebGIS (`cgwebgis`) software definition for CORA GEO `webgis.{city}.sk`; remapped **8** Slovak geoportals from `custom`.
- giscity (`giscity`) software definition for ibb DV-Systems `www.gisserver.de/{city}/`; **7** German municipal GIS tenants.
- Mapotip (`mapotip`) software definition for Czech `portal.mapotip.cz/{municipality}` municipal map portals; **137** catalogs.
- Geoportál GEPRO (`gepro`) software definition for GEPRO municipal web GIS (`{city}.obce.gepro.cz`, `{city}.gepro.cz`); **99** Czech catalogs.
- GisOnline (`gisonline`) software definition for TopGis `app.gisonline.cz/{city}`; **31** Czech municipal map apps.
- Marushka (`marushka`) software definition for GEOVAP map application server (`zipped.js` / `js/marushka.js`); **5** Czech catalogs.
- GISPLAN (`gisplan`) software definition for T-MAPY Spinbox / GIS4U / T-WIST (`{city}.gisplan.sk`, `{muni}.gis4u.cz`, `{city}.tmapserver.cz`); **128** catalogs (**88** Czech, **40** Slovak).
- ArcGIS Experience Builder (`experiencebuilder`) software definition for Esri Jimu apps (`experience.arcgis.com/experience/`, `/portal/apps/experiencebuilder/`); **193** geoportals.
- ArcGIS Web AppBuilder (`webappbuilder`) software definition for `/apps/webappviewer/` apps; **114** geoportals.
- dmCity (`dmcity`) software definition for Esri Finland `web.dmcity.fi/{city}/public/` municipal tenants; remapped **7** Finnish geoportals from `custom`.
- NetGIS Runtime (`netgisruntime`) software definition for WSP Danmark `/NetGISRuntime/basis/index.jsp`; **8** Danish municipal viewers.
- VertiGIS Studio Web (`vertigisstudioweb`) software definition for VertiGIS Studio Web viewers (`/vertigisstudio/web/?app=`, `/gcx/WebViewer/`); **29** geoportals.
- HyG Mapgis (`hygmapgis`) software definition for H&G Consultores Suite MapGIS viewers (`/mapgis/mapa.jsp`); **3** Colombian geoportals.
- GisMaster (`gismaster`) software definition for Technical Design municipal GeoPortale tenants on `geoportale.sportellounicodigitale.it/GisMaster`; **135** Italian comune catalogs (promoted from scheduled).
- Dobles Visor de Mapas (`doblesvisor`) software definition for Costa Rican municipal Leaflet cadastral viewers; **8** canton catalogs.
- myCarta (`mycarta`) software definition for Aveki Swedish municipal WebMap; **8** kommunkartor.
- Pathway Tools (`pathwaytools`) software definition for SRI Pathway/Genome Databases; **8** catalogs.
- OpenScience.si (`opensciencesi`) software definition for the Slovenian national repository platform; **7** catalogs.
- META-SHARE (`metashare`) software definition for the META-NET language-resource exchange; **6** nodes.
- Visor Urbano (`visorurbano`) software definition for Guadalajara-origin municipal urban GIS; **6** Mexican city catalogs.
- CTMGEO SigWEB (`ctmgeo`) software definition for Brazilian municipal cadastral WebGIS; **5** SIGWeb catalogs.
- InfoGIS (`infogis`) software definition for Infokartta Oy Finnish municipal map SaaS; **5** catalogs.
- OpenGov (`opengov`) software definition for Tyler Technologies local-government transparency SaaS; **4** US catalogs.
- XY Maps (`xymaps`) software definition for Eckersall municipal GIS; **4** California catalogs.
- eDatos (`edatos`) software definition for ISTAC-origin statistical data/metadata infrastructure; **3** Spanish regional catalogs.
- GeoNube (`geonube`) software definition for Cooperativa Cambalache hosted Leaflet maps; **3** Argentine municipal catalogs.
- VKOMAP (`vkomap`) software definition for Geoinfo Kazakh akimat geoportals (`/vkomap/`); **3** catalogs.
- Virtual LMI (`virtuallmi`) software definition for Geographic Solutions labor-market information (`*.virtuallmi.com`); **2** catalogs.
- PISO (`piso`) software definition for Realis Slovenian municipal GIS (`geoprostor.net`); distinct from Kaliopa iObčina.
- Retagged INSTAT WebGIS, Klosterneuburg Geoportal, and AMVA Portal Geográfico Metropolitano from `custom` to `experiencebuilder`.
- Retagged three ArcGIS Enterprise `/portal/home/` catalogs (Mendoza, Cergy-Pontoise, Angers Loire Métropole) from `custom` to `arcgishub`, and Güngören Kent Rehberi from `custom` to `netgisserver`.
- **159** Slovenian iObčina (`iobcina`) municipal GIS portals.
- **291** ArcGIS Hub and **278** ArcGIS Server geoportals (Canada, US, Ukraine, France, Chile, Costa Rica, and others).
- **77** Finnish Sitowise Louhi, **72** Finnish QWC2, and **20** Finnish Trimble Locus IMS geoportals.
- **36** Romanian GISApp municipal viewers and **31** Turkish NetGIS Server Kent Rehberi catalogs.
- **65** Indonesian open-data portals (including CKAN local governments) plus Palapa geoportals.
- **17** Taiwan DGBAS Web statistical databases and **25** South Korean indicator catalogs.
- **30** Belarusian university and academy institutional repositories (**28** DSpace plus the Belarusian State Academy of Arts and Yanka Kupala State University of Grodno catalogs).
- **22** Croatian DABAR institutional repositories and **26** GDi Visios municipal geoportals.
- **10** Indian Biological Data Centre archives and further Indian scientific repositories.
- **7** South African DSpace institutional repositories promoted from scheduled review: SAMRC InfoSpace, Sol Plaatje OpenHub, UMP Open Scholarship, NWU Boloka, UFS KovsieScholar, TUT Digital Open Repository, and University of Venda.
- **6** Cuban scientific repositories: ALMA Universidad de Pinar del Río (InvenioRDM), DSpace at UCf, UCLV, and Universidad de Guantánamo, plus the national and Artemisa biomedical thesis repositories.
- **5** North Macedonia catalogs: EPrints at UGD, UKLO, and University of Tetova; International Vision University; and the Repo-MK national research-repository search.
- **4** Africa-level catalogs: FeSeRWAM West Africa fertilizer and seed map, Lake Chad Information System, OFAC/COMIFAC forest observatory, and RIHA African herbaria.
- **4** Kuwait scientific repositories (AUK, IUK, and AOU DSpace; KFAS Research Portal on Elsevier Pure).
- **4** Seychelles catalogs (NBS ecosystemology and flora Shiny apps, Seychelles Plant Gallery, and UniSey ResearchConnect).
- Coverage-gap scientific repositories and biodiversity catalogs across small states and the Global South, including Oman Shuaa (Islandora), Malta OAR@UM, San Marino IRIS, Timor-Leste RCN/IOB and the national biodiversity bank, Palau coral-reef collections, Marshall Islands radioecology and nuclear document databases, Vanuatu and Samoa Symbiota herbaria, Pacific Biodiversity Information Facility, SPC Digital Library, Belize BERDS, ISA DeepData (Jamaica), Guam hydrologic atlases and University of Guam DSpace, and university IRs in Afghanistan, Burkina Faso, Brunei, DRC, Fiji, Gambia, Comoros, Mali, São Tomé, Tajikistan, and Trinidad.

### Changed

- Retagged Alingsås karta from `custom` to `experiencebuilder` after a live redirect to `experience.arcgis.com`, and Kiruna karta from `custom` to `webappbuilder` after a live `/apps/webappviewer/` probe.
- Retagged GESIS ZACAT `/webview/` from `custom` to `nesstar`.
- Retagged University of St Andrews research data portal from `custom` to `pure` after a live Elsevier Pure probe (`research-portal.st-andrews.ac.uk`).
- Retagged GRSF (i-marine) and Gaia Blu Cruise Inventory from `custom` to `d4science` after live gCube CKAN data-catalogue probes.
- Discovery guides now include hunt patterns from post-v1.18.0 sessions: national harvest sources (data.go.id, datos.gob.es, opendata.swiss, data.gov.ru, …), dataset-bearing university IRs (OpenDOAR/ROAR), country indicators leftovers, and named directories (ODIS, CoreTrustSeal, WIS2 GDC, STAC Index, GeoNode gallery). Agent checklist and improve playbook updated with those prompts, accept/reject rules, and a refreshed priority queue.
- Promoted the remaining **7** scheduled South African institutional repositories and **135** Italian GisMaster comuni to entities after live URL checks. Scheduled queue is now empty (**0**).
- Added San Marino (`SM`) to the `COUNTRIES` map in `scripts/constants.py`.
- Regenerated dataset exports to match source YAML: **29,816** catalogs, **0** scheduled, **366** software. Quality analysis reports **0** issues across **29,816** records.

### Removed

- **10** Kazakhstan university institutional repositories with no dataset records (publication-only IRs): Kostanay Regional University, West Kazakhstan Marat Ospanov Medical University, MNU NARA, Buketov Karaganda University, Karaganda University of Kazpotrebsoyuz, L.N. Gumilyov ENU, KazNARU, Satbayev University, SDU, and Karaganda Medical University.
- Duplicate US ArcGIS Server records for Fort Bend County (`giswebfortbendcountytxgov`, wrongly filed under `US-DC`) and Will County GIS REST (`giswilcoorg`).
- IBESTAT Open Data Service (`ibestatedatosio`) after the Balearic indicators catalog moved to the eDatos record.



## [1.18.0] - 2026-08-28

**GitHub Release**: [v1.18.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.18.0) - Published August 28, 2026

### Added

- **2,243 net new catalog entries** since v1.17.0; registry source now **24,993** entities (**7** scheduled) across **219** country/territory folders.
- **20 software definitions**; software catalog now **282** platforms: Archipelago Commons (`archipelago`), Redivis (`redivis`), MapCentia GC2 (`gc2`), wetransform hale»connect (`haleconnect`), BirdMap Africa (`birdmap`), Istat Data Browser (`istatdatabrowser`), Geo-System e-mapa.net (`emapa`), Loftmyndir Kortasjá (`loftmyndir`), Alta Vefsjá (`alta`), DiVA Portal (`divaportal`), Swing / inCijfers (`swing`), CLLD (`clld`), Bulplan UNIMAP (`bulplan`), Tobel GIS (`tobel`), geoportal.ch (`geoportalch`), Evrymap (`evrymap`), Hajk (`hajk`), NIRAS KortInfo (`kortinfo`), OpenGDC (`opengdc`), and TalkBank (`talkbank`).
- **257** US ArcGIS Server geoportals from the MappingSupport federal/state/county/city GIS server list (live REST roots not already in the registry). Includes BLM state adaptors, USFS/NOAA/USGS/FEMA services roots, and municipal/county directories.
- **148** ArcGIS Hub geoportals promoted from scheduled review (US local/state hubs plus Canada, the UK, Ireland, New Zealand, and others).
- **48** India catalogs: **27** geoportals (**19** ArcGIS Server REST directories including NIC Bharat Maps / WebGIS / BharatNet, India-WRIS, NWIC, TGRAC Telangana, HSAC Haryana, and APCRDA, plus Bhukosh, VEDAS, Bhoomi, KGIS, NESDR DKAN, India Observatory GeoNode, and West Bengal Nagar GIS); **15** scientific repositories (ICAR-NBPGR genebank and PGR portals, KRISHI, IMD, INCOIS, NICES, NCMRWF, NCPOR, NCS earthquake catalogue, WDC Geomagnetism Mumbai, IndOBIS IPT, and related hosts); CivicDataLab and National Water Data Portal (CKAN); Bengaluru Open Data; Kerala Data Portal; IIPS microdata; and AIKosh.
- **3** BirdMap Africa country/continental catalogs: Kenya Bird Map, Atlas des oiseaux du Sénégal, and the African Bird Atlas Project hub (`www.birdmap.africa`).
- **26** Nigeria catalogs: **13** state OCDS/e-procurement portals (Abia, Adamawa, Anambra, Bauchi, Ebonyi, Edo, Ekiti, Jigawa, Kogi, Lagos, Ogun, Osun); BudgIT Open States and GovSpend; Nigeria Foreign Trade Monitor and Health Atlas (Open Data for Africa / Knoema); **7** DSpace institutional repositories (Bells, OAU, UNILAG, Ibadan, Abuja, CBN, NIRIS); CBN Digital Commons; and the Nigerian Bird Atlas.
- **16** African and Central Asian indicator catalogs: DHIS2 HMIS (DRC SNIS, Cameroon, Mozambique SISMA, Senegal, South Africa webDHIS); KNBS Kenya CPI Explorer and Census DataBrowser; Stats SA census dissemination; Namibia NSA census; INSTAT Gabon national accounts and IHPC; SIGSEF Côte d'Ivoire; Maustats Mauritius; Kyrgyz NSC open data; Senegal Open SDG and ANSD locality directory.
- **5** Thailand catalogs: NSTDA Data Catalog (CKAN), TH-BIF, TBRC, ASEAN Microbial Database (AmiBase), and Queen Sirikit Botanic Garden Living Plant Database.
- **4** Pakistan catalogs: KP Bureau of Statistics portal, NIPS public microdata, SDPI Data for Development, and Forman Digital Repository.
- **11** Danish MapCentia GC2 / Vidi geoportals: Nordjyllands Trafikselskab, Midttrafik, Sydtrafik, Assens, Middelfart, Dragør, Furesø, Geo Fyn, Gate 21, Region Midtjylland, and Region Hovedstaden.
- **2** German hale»connect tenants: GDI InspireUmsetzer (Hesse) and Stadt Hildesheim.
- Indonesian Culture Collection (InaCC) and Openscience.vn research data platform.
- Archipelago Commons catalogs: Plant Virus Italy / PLAVIT (`archiplavittocnrit`), Vitis Grinzane (`vitisgrinzaneipspcnrit`), and UNAM IIBI digital preservation (`archivodigitaliibiunammx`).
- **11** Redivis organization workspaces (Stanford Data Farm, Yale Data Green, Duke, Columbia, Carnegie Mellon, Georgetown, Northwestern, UCLA Library, Environmental Impact Data Collaborative, Center for Surgery and Public Health, and PGSSC surgical epidemiology).
- **40** central-bank and monetary-authority indicators catalogs (custom statistical pages plus Danmarks Nationalbank StatBank on PxWeb).
- **44** national statistical-office indicator catalogs and **9** intergovernmental statistical databases (IsDB, ITC, ICCAT, ITTO, NAFO, SPRFMO, International IDEA, SIELAC).
- **5** EPrints repositories: Organic Eprints, Goldsmiths Research Online, CMFRI Digital Repository, NIAS Repository, and Repository@USM.
- Chinese Academy of Sciences science-data centers promoted from scheduled review (InstDB and custom hosts that responded), plus LANDFIRE, USGS Publications Warehouse, USGS CMGDS, Alaska DGGS, and the Southern California Earthquake Data Center.
- Geoportals including Africa GeoPortal, Scholars GeoPortal, NASA Worldview (GIBS), Geomolg, NCES EDGE, NIFC Open Data, SERVIR Global GeoServer, k.LAB Integrated Modelling, LIWO flood information, and **13** additional GeoServer catalogs.
- API catalogs for the DB API Marketplace and the Riksbank API Portal; marketplaces Opendatabay and Centific; Epoch AI Data (ML); Datasets.ai search; and the mldata.opendata.ai CKAN sandbox.
- **651** scientific repositories from later coverage passes, including **354** DSpace (Italy AIR/IRIS, Canada Scholaris, Mexico CONACYT `repositorioinstitucional.mx`, Spain, Kenya, Greece, Sri Lanka, Portugal, Colombia, South Africa, India, Bangladesh, Kazakhstan, Moldova, Turkey, New Zealand), **41** CLLD comparative-linguistics databases, **39** Japanese WEKO3, **33** EPrints, **21** Swedish DiVA Portal, **15** Elsevier Pure, **11** Digital Commons, **10** Polish Omega-PSIR, **8** Dataverse, **8** DSpace-CRIS, and **4** Austrian PHAIDRA.
- **183** Swing / inCijfers indicator catalogs: **141** Netherlands (municipal, provincial, GGD, and thematic databanks), **41** Flanders, and the Euregional Health Atlas.
- **125** Polish e-mapa.net county and city geoportals.
- **77** Thai local-government CKAN portals on `*-local.gdcatalog.go.th`.
- **77** Icelandic geoportals, including **53** Loftmyndir Kortasjá (`map.is`) and **21** Alta Vefsjá (`geo.alta.is`) tenants.
- **52** Slovenian iObčina municipal GIS portals.
- **26** Swiss geoportal.ch cantonal tenants.
- Geoportal product hunts: **19** Danish KortInfo, **17** Finnish Trimble Locus IMS, **11** Swedish Hajk, **11** Bulgarian Bulplan UNIMAP, **10** Danish Spatial Suite webkort, **9** Romanian GISApp, **6** Bulgarian Tobel GIS, and **4** Greek Evrymap (Chalkidona, Kassandra, Thermaikos, Floodguard).
- **21** South Korean catalogs (Gyeonggi municipal data portals plus KASI, KEI, ETRI, KIMM, KARI KPDS, and KISTI AIDA); **21** Russian scientific archives and regional open-data portals plus **3** Geometa GIS OGD (Khakassia, Penza, Kazan); **13** Argentine municipal CKAN (Pais Digital and city catalogs).
- **13** World-level indicator and open-data catalogs (Climate TRACE, Climate Watch, Ember, Gapminder, EITI, IATI, Global Energy Monitor, IFRC GO, ODIN, IDMC, OCP Data Registry, and related hosts).
- **6** Istat Data Browser hubs (Coeweb, Sistan Hub, INPS, AstatData, MarcheData, KNBS Open Data); **5** Slovak POMO SAM municipal open-data portals; **3** Dutch OpenGDC catalogs (Land van Cuijk, Oss, Hilversum); **5** government API directories (API Setu, APEX Cloud, bund.dev, Brazil Conecta, e-Gov Japan).
- `properties.is_national` classifier (`scripts/national_catalog.py`) and `scripts/fix_is_national_flags.py` to unset the flag on agency, thematic, scientific, and subnational catalogs.



### Changed

- Rewrote `README.md` for consumers, contributors, and agents: DuckDB quick start, export table, related projects, and contribution commands. Removed the outdated Data sources list (installation galleries live in [docs/discovery.md](docs/discovery.md)).
- Clarified `properties.is_national`: `true` only for the country's official catalog of that type (national open-data portal, NSDI/geoportal, or NSO product), not federal ownership. Set `is_national: false` on **988** agency/thematic/scientific/subnational records that had been marked national.
- Retagged the existing Redivis hub (`rediviscom`) from `custom` to `redivis` and documented the public OpenAPI.
- Retagged Odder and Ballerup MapCentia tenants from `custom` to `gc2`; retagged hale»connect public cloud, GovConnect pmINSPIRE, and Komm.ONE Geodienste to `haleconnect`; retagged SABAP2 from `custom` to `birdmap`.
- Retagged existing catalogs onto new or corrected software IDs: Grambank and Lexibank to `clld`; TalkBank, CHILDES, AphasiaBank, and FluencyBank to `talkbank`; Nijmegen, Groningen, and Utrecht open data from Drupal to `opengdc`; Limburg dataportaal to `swing`; Luleå `urn.kb.se` to `divaportal`; four Polish CRIS portals to `omegapsir`; Jakarta Satu Data to `udata`; Seoul data portal to `seoulopendataplaza`.
- Retagged Lu'an Public Data Open Platform (`dataluangovcn`) from `custom` to `oportal`.
- Retagged IstatData (`deesploradatiistatit`) and Malta IRIS (`statdbnsogovmt`) from `.Stat Suite` to `istatdatabrowser`.
- Datarade marketplace moved from the retired `datarade.com` US record to `datarade.ai` (Berlin). Deutsche Bahn open-data infoportal retagged from CKAN to custom after the 2024 catalog retirement; APIs live on the new DB API Marketplace record.
- Bundesbank statistics landing URL updated; EGA and gnomAD metadata, endpoints, and identifiers refreshed.
- Promoted **289** catalogs from scheduled review after live URL checks (**164** earlier in this cycle, then **36** India/Nigeria/Pakistan records, then **89** from a coverage-gap discovery pass). Scheduled queue now holds **7** South African institutional repositories pending live promotion (InfoSpace MRC, OpenHub SPU, OpenScholar UMP, NWU, UFS Scholar, TUT VITAL, Univen DSpace).
- Egypt CAPMAS (`wwwcapmasgoveg`) now records the public indicator REST API on port 8080 (`api: true`).
- Regenerated dataset exports to match source YAML: **24,993** catalogs, **7** scheduled, **282** software. Quality analysis reports **0** issues across **24,993** records.
- Discovery and harvest guides index the 20 new software IDs (including Evrymap, Hajk, KortInfo, OpenGDC, TalkBank, e-mapa.net, Loftmyndir, Alta, DiVA, Swing, CLLD, Bulplan, Tobel, and geoportal.ch). Consumer docs (`README.md`, `docs/ai-consumers.md`, `docs/exports.md`, `docs/query-examples.md`, `llms.txt`) describe native DuckDB `LIST`/`STRUCT` nested types. DATASHEET geographic/type mix refreshed from current YAML.
- Agent improvement playbook ([docs/agents/improve.md](docs/agents/improve.md)) distilled from ~3,000 discovery, review, and quality sessions: software-first hunts, country-shape gaps, scheduled promote loop, and `is_national` / endpoint anti-patterns.



### Fixed

- `builder.py build` now writes `datasets.duckdb` with native DuckDB `LIST` and `STRUCT` types (matching `full.parquet`) instead of collapsing nested fields to VARCHAR JSON strings.
- Dropped invalid `owner.location.macroregion` on GeoRhena (`sdigeorhenaeu`); that field is only allowed under `coverage`.



### Removed

- Duplicate Datarade record at `datarade.com` (`dataradecom`); keeper is `dataradeai`.
- **8** scheduled catalogs dropped without promotion: Hamilton ArcGIS Hub duplicate of Open Hamilton (`dataspatialsolutionsopendataarcgiscom`), deprecated IBM Data Asset eXchange landing page (`developeribmcom`), HTTP 502 (`wwwcityghgcom`), three unreachable Chinese hosts (`bisicstcloudcn`, `cjgeodatacugeducn`, `loessgeodatacn`), the empty Niger State infrastructure GIS dashboard (`infrastructurenigerstategovng`), and BBMP Bengaluru GIS REST (`gisappbbmpgovin`, HTTP 502).



## [1.17.0] - 2026-08-25

**GitHub Release**: [v1.17.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.17.0) - Published August 25, 2026

### Added

- **2,608 net new catalog entries**; registry source now **22,750** entities (**0** scheduled) across **219** country/territory folders, including first entity roots for **Jersey (JE)** and **Saint Helena (SH)**.
- **15 software definitions**; software catalog now **262** platforms: IMF National Summary Data Page (`imfnsdp`), ODWeb (`odweb`), LabKey Server (`labkey`), Synapse (`synapse`), XNAT (`xnat`), OMERO (`omero`), Kadi4Mat (`kadi4mat`), e!DAL (`edal`), NOMAD (`nomad`), InterMine (`intermine`), GRIN-Global (`gringlobal`), PlutoF (`plutof`), JGI Genome Portal (`jgi`), cBioPortal (`cbioportal`), and ESA Science Archive (`esasciencearchive`).
- Five South Korean catalogs promoted from scheduled review: KOSIS North Korea Statistics, the Ministry of Unification North Korea Information Portal, NGII National Land Information Platform, KINU DSpace, and NKHR Larchiveum.
- CRITICAL quality rule `INVALID_NESTED_TYPE` for mixed nested leaf types that break DuckDB/Parquet STRUCT and LIST inference (country/macroregion ids, tags, `dataset_count_reported`).
- Eswatini NDMA Digital Risk Database GeoNode (`geonodendmaorgsz`), the national disaster-risk SDI also served at `geonode.ndrma.org.sz`.
- SISALRIL Portal Estadístico (`redatamsisalrilgobdo`), the REDATAM-backed health-insurance catalog of the Dominican Republic Superintendency of Health and Occupational Risks listed on CELADE's online-process index.
- OpenAIRE Graph data-source harvest (`scripts/extract_openaire_portals.py`): list dataset-publishing portals from the Graph v3 API, dedup on host against DuckDB, and add misses under `data/scheduled/` ([docs/openaire-sync.md](docs/openaire-sync.md)).
- **2,409** scientific repositories promoted from the OpenAIRE Graph harvest after live URL review (data repositories and dataset-publishing IRs, each with an `identifiers[]` row `id: openaire`).
- **9** UK local-government Cadcorp SIS WebMap geoportals (Barnet, Charnwood, Derby, Medway, North Norfolk, Sefton, Stoke-on-Trent, West Northamptonshire, West Lothian).
- **105** IMF National Summary Data Page catalogs from the DSBB directory (**118** `imfnsdp` records in total).
- First entity roots for **Jersey (JE)** (Open Data Jersey) and **Saint Helena (SH)** (St Helena Data Portal, inactive).
- Domain scientific catalogs on the new software IDs: **25** InterMine, **13** GRIN-Global, **10** ESA Science Archive, **10** Synapse, **6** each LabKey / XNAT / OMERO, plus cBioPortal, Kadi4Mat, and JGI.



### Changed

- Remapped leftover `software.id: custom` catalogs onto existing products: IPT (`wwwgbifes`), OntoPortal (SIFR BioPortal, MedPortal), DSpace (RIULL, RIUBU, Cambridge), dLibra (UJK, KPBC), DataLad (registry and hubs), Oracle APEX (IPK Gatersleben), ArcGIS Server (Geology Cloud), Open SDG (Serbia), plus 13 IMF NSDP pages onto `imfnsdp` and 3 Chinese `/odweb/` portals onto `odweb`.
- Serbia catalogs reviewed: quoted UN M49 `039`; marked dead hosts inactive (Zastrugis OpenDataSoft/Huwise, srsrb ArcGIS Hub, OpenShift IPT, MRE ArcGIS REST, SEPA CKAN); moved faculty/city catalogs into ISO subregions (RS-00, RS-07, RS-10, RS-12, RS-20); corrected DSpace names/owners from OAI Identify; documented live harvest endpoints.
- Sierra Leone IGIS ArcGIS Hub (`igisdatahubdstihubarcgiscom`) and DSTI Education Data Hub (`educationdatahubdstigovsl`) marked inactive; Open Data Sierra Leone (`opendataslgovsl`) notes DNS/TLS timeouts. NaSIS retagged as WordPress with `wp-json`/`feed`; Njala DSpace gained OAI-PMH and sitemap; SSL NADA gained catalog/CSV export endpoints (13 studies); EPA GRS portal title and DHIS2 login-wall notes updated.
- South Sudan WIS 2.0 in a box (`wis2meteosouthsudancomss`) now uses HTTPS for the node and pygeoapi endpoints, with harvest tags and SYNOP holdings noted.
- South Sudan CLiMIS (`climissouthsudanorg`) description now covers the public dashboard domains (markets, CPI, rainfall, IPC); the NBS NADA (`ssnbsmicrodatahubcom`) is documented as a HugeDomains park with no replacement archive on nbs.gov.ss.
- Eswatini Drought Monitor (`cdiendmaorgsz`) now records its public OpenAPI and monthly CDI maps API; the Meteorological Service WIS2 node is marked national with harvest tags.
- Chile INE REDATAM (`redataminegobcl`) now records the related `redatam-ine.ine.cl` Webserver host; Ecuador INEC REDATAM (`redataminecgobec`) records the CELADE-listed `/redecu/` portal path.
- Scheduled queue cleared (**0** remaining). Source YAML is **22,750** entities across **219** country/territory folders. Working-tree JSONL, Parquet, and DuckDB exports rebuilt to match (**22,750** catalogs, **0** scheduled, **262** software).
- National catalogs moved under `{CC}/Federal/`, with type and subregion path corrections. Jersey open data moved out of GB into `JE/`; the St Helena CKAN moved into `SH/` and marked inactive.
- Discovery and harvest hub pages, agent checklists, identifiers, incremental recipes, and search-tool starters now surface the v1.16.0 software IDs (G3W-SUITE, Trimble Locus / Louhi / Landfolio, Spatial Suite, GEUSMAP, GISApp, iObčina, Cadcorp, iShare, M.App Enterprise, CubeWerx, Sentinel Hub, PxStat, TabNet, FENIX, SparkMap, Goal Tracker, DataWarehousePro, Beyond 20/20, StatPlanet, RDF Online Repository, ResourceContracts, Guangxi) plus Converis, OpenAIRE, IMF NSDP, ODWeb, LabKey, Synapse, XNAT, OMERO, Kadi4Mat, e!DAL, NOMAD, InterMine, GRIN-Global, PlutoF, JGI, cBioPortal, and ESA Science Archive. Harvest docs state **262** software definitions.
- Quality analysis reports **0** issues across **22,750** records. Harvest endpoints written onto IMF NSDP, InterMine, ESA Science Archive, GRIN-Global, Synapse, LabKey, and other API-capable software.
- Catalog schema now requires string country/macroregion ids, string tags, and integer `dataset_count_reported` (no mixed scalar types).
- Singapore catalogs moved under `SG/Federal/`; data.gov.sg harvest APIs and GovTech ownership recorded; LTA DataMall and SingStat Table Builder APIs documented; SG-MDH API fields aligned with deprecated status. OpenAIRE scientific records cleaned (AlloMAPS, Interfil, WOVOdat, 2DMatPedia); TTD moved to China (`dbidrblabnet`); Model Zoo retagged as an ML catalog and Nexdata as a marketplace. NUS SHGIS ArcGIS REST and Yale-NUS Dataverse marked inactive; NParks TRSGIS described as a UAT host.



### Fixed

- IMPORTANT quality issues: set `api: true` / `api_status: active` on **120** catalogs that already had harvest endpoints (plus **3** Kadi4Mat REST catalogs); moved **14** files into `scientific/` or `opendata/` to match `catalog_type`; merged duplicate University of Granada and ERMIS-F geoportal records; set Integrity GIS owner subregion to Missouri; retagged the IPC Administración Local ArcGIS Hub template as Community.
- Mixed nested YAML types that collapsed DuckDB/Parquet nested columns to `JSON`: Norway `country.id` parsed as boolean `false` (unquoted `NO`), integer tag `911`, `{tag: ...}` tag mappings, string `dataset_count_reported`, and unquoted M49 macroregion id `155`.
- MEDIUM quality sweep: inactive catalogs aligned to `api: false` / `api_status: inactive`; placeholder titles replaced; software-expected harvest endpoints filled; short tags and a Wales subregion name corrected.



### Removed

- Duplicate catalog records merged into keepers: Cyprus ERMIS-F geoportal (`ermisgeoportalcyiaccy`, same URL as `geoportalermisfeu`) and University of Granada Open Data (`opendataugresdataset`, same URL as `opendataugres`).
- Cocos (Keeling) Islands (`CC`) and `Unknown` country folders (records recategorized or dropped).
- **3** Cadcorp scheduled viewers that did not respond (Wirral WebMap9, Bury ExternalWebMap, Inverclyde Maps).
- **664** OpenAIRE scheduled sources that were dead, duplicate of an existing entity, a staging host, a hijacked/parked domain, or not a catalog (software forges, journal pages, single publications).



## [1.16.0] - 2026-08-24

**GitHub Release**: [v1.16.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.16.0) - Published August 24, 2026

### Added

- **1,002 net new catalog entries** (1,010 new IDs; 8 removed after v1.15.0); registry source now **20,142** entities (**12** scheduled) across **218** country/territory folders, including a first entity root for **Isle of Man (IM)**.
- **24 software definitions**; software catalog now **247** platforms: Trimble Locus IMS (`trimblelocus`), Sitowise Louhi (`louhi`), Trimble Landfolio (`landfolio`), Spatial Suite (`spatialsuite`), GEUSMAP (`geusmap`), GISApp (`gisapp`), iObčina (`iobcina`), G3W-SUITE (`g3wsuite`), Cadcorp SIS WebMap (`cadcorp`), Astun iShare (`ishare`), Hexagon M.App Enterprise (`mappenterprise`), CubeWerx CubeSERV (`cubewerx`), Sentinel Hub (`sentinelhub`), DataWarehousePro (`datawarehousepro`), Goal Tracker (`goaltracker`), RDF Online Repository (`rdfrepository`), ResourceContracts (`resourcecontracts`), the Guangxi Public Data Open Platform (`gxopendata`), PxStat (`pxstat`), TabNet (`tabnet`), FENIX (`fenix`), Beyond 20/20 Web Data Server (`beyond2020`), SparkMap (`sparkmap`), and StatPlanet (`statplanet`).
- **376 scientific repositories**, including **135 DSpace** (Spain, Finland, Zambia, Argentina, Colombia, Germany, Uganda, Malawi, Botswana, Mongolia, and others), **118 Figshare** (US, UK, World event/org tenants, New Zealand, Australia, Germany, Singapore), **23 Hyrax** (British Library Independent Research Organisation repositories and US campuses), **13 Elsevier Pure** (Israel and Hong Kong), **7 DSpace-CRIS**, **5 Atlas of Living Australia** collection portals, **4 Converis**, **4 Elsevier Digital Commons**, **4 WEKO3**, and **3 Omega-PSIR**.
- Geoportal products: **22 Spatial Suite** webkort sites (Denmark, plus two in Sweden), **19 Sitowise Louhi** Finnish municipal and regional viewers, **18 Trimble Landfolio** mining cadastre map portals, **15 GEUSMAP** geology viewers (Denmark and Greenland), **12 Trimble Locus IMS** Finnish city map services, **12 G3W-SUITE** Italian WebGIS (Trento, Roma Capitale, Palermo, Gran Paradiso, ARPA Lombardia, and others), **22 GeoNetwork**, **27 ArcGIS Server**, **17 ArcGIS Hub**, **11 GeoServer**, **8 GeoNode**, **8 Open Data Cube** OGC Web Services (Digital Earth Australia/Africa/Pacific/Sweden, CSIRO EASI, Swiss Data Cube, WFP), and **5 DMI pygeoapi** Open Data APIs.
- Open data and contracts: **24 CKAN** portals, **18 RDF Online Repository** mineral and petroleum transparency sites, **5 ResourceContracts** / OpenLandContracts portals, **29 Indonesian** Satu Data and ministry portals, plus national and local portals in Mexico, Paraguay, Argentina, Taiwan, and **12 Mongolian** catalogs (Glass Account, EITI, procurement, SDG dashboard, iMORI/UFE DSpace).
- Indicators: **15 Open SDG** country and city sites, **11 SparkMap** US community and health data hubs, **9 DHIS2** HMIS sites, **9 DATASUS TabNet** (`tabnet`) installations (national hub plus ANS, six state, and two municipal), **8 Goal Tracker** SDG platforms, **8 PxWeb** statistical databases (mostly Sweden), **7 SuperSTAR / SuperWEB2** table builders (ABS TableBuilder, AIHW Data Explorer, VOCSTATS, TRA Online, Health Workforce Data, Stat-Xplore, Scotland’s Census), **7 SDMX-RI** APIs, **6 DataWarehousePro** central-bank warehouses, **6 Open Data for Africa / Knoema** NSDP hubs, **5 FENIX** FAO indicator catalogs (AMIS, AIDmonitor, DAD-IS, WIEWS, FAO/WHO GIFT), **7 ASEAN** regional dashboards, Beyond 20/20 (Castilla-La Mancha IES and JODI), and EC-OECD STIP Compass (StatPlanet).
- **76 US catalogs**, including **59** scientific repositories (Figshare, Hyrax, Digital Commons) and **10** SparkMap indicator hubs; **50 Finnish** catalogs (31 geoportals and 18 scientific repositories); **48 Danish** catalogs (Spatial Suite, GEUSMAP, DMI pygeoapi); **43 UK** catalogs (**41** scientific: Figshare and British Library IRO Hyrax).
- **33 Brazilian** catalogs (16 geoportals including GeoSampa, IDE-Sisema, IEDE/RS, PRODEMGE, ANEEL SIGEL, Army BDGEx, INEA, and TCE-RO, plus TabNet); **28 Spanish** (**21 DSpace**, Open SDG, Beyond 20/20); **23 Italian** (12 G3W-SUITE plus Lombardia, Veneto, Sicilia, Emilia-Romagna, Torino, Lecce CKAN, DASSI, Earth-prints, ISPRA, MiC, data.CNR.it); **23 Mexican**, **21 Peruvian**, **20 Argentine**, **20 Swedish**, **18 German**, and **15 Australian** catalogs (SuperSTAR, ALA, Digital Earth / EASI OWS).
- **16 polar / Arctic / Greenland catalogs** promoted from scheduled (SIOS, NunaGIS, Asiaq, PGC FRIDGE, GTN-G, WGMS, BarentsWatch, INTERACT GIS, and related hosts).
- **6 Mauritius catalogs**: MOI Ocean Database (GeoNetwork), Mauritius Ocean Observatory E-Platform (GeoNode), Mauritius Research Repository, National OER Repository of Mauritius (DSpace), Observatoire de l'Environnement Data ODE portal, and the Mauritius ICT Indicators Portal.
- **2 Eswatini catalogs**: the NDMA Eswatini Drought Monitor and the Ministry of Finance Open Data for Africa hub (distinct from the CSO country portal).
- **14 catalogs promoted** from the remaining Africa/Asia/Latin America scheduled queue: Mali SICAM mining cadastre; Senegal petroleum cadastre, PGIIS flood geoportal, and Géorépertoire; Tunisia national public-data register; Burkina Faso NENDO school map; Botswana DSpace IRs at BUAN, BIUST, and Botho University; Myanmar MERAL (WEKO3) and marine MSP geoportal; Kuala Lumpur DBKL City Planning System; Surat Municipal GIS; and Lima SIM.
- **12 scheduled** Cadcorp SIS WebMap viewers pending live confirmation (UK councils: Barnet, Bury, Charnwood, Derby, Inverclyde, Medway, North Norfolk, Sefton, Stoke-on-Trent, West Lothian, West Northamptonshire, Wirral).
- Discovery fingerprints and harvest recipes for the 24 new software IDs (`docs/discovery-geoportals.md`, `docs/discovery-geoportals-viewers.md`, `docs/discovery-geoportals-sdi.md`, `docs/discovery-opendata.md`, `docs/discovery-indicators.md`, `docs/harvest-viewers.md`, `docs/harvest-geoportals.md`, `docs/harvest-earthdata.md`, `docs/harvest-indicators.md`).



### Changed

- Drop Python 3.9; supported and CI-tested versions are **3.10–3.12**. Remove the `pyorc<0.11` pin that existed only for 3.9 wheels.
- SuperSTAR (`superstar`) software definition rewritten: WingArc Australia SuperWEB2 statistical table builder (not the STR hotel-benchmarking product). Website, owner, country, SDMX support, and capabilities updated.
- Mauritius OpenData portal (`datagovmuorg`) migrated from DKAN to CKAN 2.11; catalog URL is now `https://data.govmu.org`. Statistics Mauritius NSDP description updated from e-GDDS to SDDS Plus.
- Recategorized **46** catalogs into the correct country, Federal/subregion, or type folder (including Buenos Aires city open data → AR-C, MinCyT datasets → AR Federal, Edo State open data → NG-ED, and US Other ArcGIS Hubs into Qatar, Sudan, and Uganda).
- Retagged existing catalogs onto the new software IDs: **15** Guangxi public-data tenants (`gxopendata`), **5** Romanian GISApp viewers, **3** iObčina/iOpćina viewers, **5** CKAN (including 4 OpenEI repositories), **2** PxStat (CSO Ireland, NISRA), national DATASUS TabNet, FAOSTAT onto FENIX, All Things Missouri onto SparkMap, Almada GeoPortal onto M.App Enterprise, JODI World Database onto Beyond 20/20, and Sentinel Hub Catalog from `stacserver`. Replaced FAOSTAT’s generic fao.org sitemaps with the FENIX `/faostat/api/v1/` groups-and-domains endpoint.
- Moved Eswatini national catalogs under `SZ/Federal/`; pointed the WIS2 owner to the Meteorological Service site and the CSO Open Data for Africa owner to the Central Statistical Office page.
- Clarified names, coverage, and owners on existing GeoSampa, IEDE/RS, and IDE-Sisema Brazil geoportal records, and corrected Italy coverage, owner, and names on Umbria open data (IT-55), Lombardia ArcGIS REST, ACS Beni Culturali CKAN, Emilia-Romagna GeoNetwork, Veneto IDT GeoServer, Sicilia SITR ArcGIS REST, Comune di Udine, MUR USTAT HTTPS, and UniData Bicocca.
- Refreshed metadata on **992** existing catalogs. HTTP-verified endpoints written onto **209** records and `api: true` onto **61**. Marked **35** catalogs inactive and **21** deprecated.
- Cleared the polar/Arctic scheduled queue (**16** promoted, **1** removed), then the remaining Africa/Asia/Latin America queue (**14** promoted, **1** removed). New scheduled queue is **12** Cadcorp UK viewers.
- Regenerated dataset exports: **20,142** catalog records (entities); **247** software definitions; **12** scheduled (**20,154** in `full.jsonl`). Quality regression baseline refreshed after the catalog additions.



### Removed

- **8 catalog entries** removed as superseded or duplicate: Cameroon SDG Hub, Finland Paikkatietohakemisto, Guinea-Bissau Open Data for Africa at the old hostname, Vytautas Magnus University CRIS at the old host, the Nigeria NBS NADA catalog, the NZ Open Data Network GeoServer copy at the Federal geo path, Togo `sigm.tg` ArcGIS REST, and the World-folder Côte d'Ivoire mining-cadastre ArcGIS copy.
- Greenland Mineral Resources geoportal dropped from scheduled without promotion.
- WASCAL Hydromet Network (`wascal-hydromet-net.org`) dropped from scheduled without promotion: the hostname now redirects to an empty WordPress site, and station data remains on the existing WASCAL Data Discovery Portal.



## [1.15.0] - 2026-08-22

**GitHub Release**: [v1.15.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.15.0) - Published August 22, 2026

### Added

- **720 net new catalog entries** (809 new IDs; 89 removed after v1.14.0); registry source now **19,140** entities (**17** scheduled) across **217** country/territory folders.
- **12 software definitions**; software catalog now **223** platforms: mviewer (`mviewer`), Geocortex Essentials (`geocortex`), Isogeo (`isogeo`), QGIS Server (`qgisserver`), openEO (`openeo`), MapGIS IGServer (`mapgisigserver`), Breedbase (`breedbase`), Tripal (`tripal`), VEuPathDB (`veupathdb`), MassBank (`massbank`), ioChem-BD (`iochembd`), and ESGF (`esgf`).
- **471 scientific repositories**, including domain coverage for bioinformatics and genomics, chemistry, materials and engineering, astronomy, linguistics, agriculture, and biodiversity (NCBI/EMBL-EBI, NASA/ESA, CLARIN, USDA, NIST, and related hosts).
- Crop, pathogen, chemistry, and climate databases on new shared-product IDs: **19 Tripal** (CottonGen, SoyBase, GDR, TreeGenes, PeanutBase, Citrus, CarrotOmics, PulseDB, Vaccinium, SpinachBase, i5k Workspace, CorkOakDB, Kiwifruit, LiceBase, and others), **15 VEuPathDB** organism and project sites (PlasmoDB, FungiDB, VectorBase, AmoebaDB, CryptoDB, ToxoDB, ClinEpiDB, MicrobiomeDB, OrthoMCL, and others; TriTrypDB retagged from `custom`), **8 ESGF** Metagrid/CoG portals (LLNL, ORNL, NERSC, DKRZ, CEDA, NCI, IPSL, LIU; Earth System Grid Federation retagged from `custom`), **6 Breedbase** (CassavaBase, MusaBase, YamBase, SweetPotatoBase, Triticeae Toolbox, Sol Genomics Network), **5 ioChem-BD** Browse nodes (ICIQ hub, Girona, Toronto Matter Lab, Jagiellonian; BSC node retagged from `custom`), and **4 MassBank** instances (Europe, IPB Halle, Japan, MoNA).
- **220 US catalogs**, including **190** scientific repositories, **12** geoportals, and **11** machine-learning catalogs (TCIA, Civitai, UCI KDD, MLCommons, DrivenData, Open Graph Benchmark, EvalAI, Foundry, TDC, PMLB, Wolfram Neural Net Repository).
- **90 World catalogs**, including **33** UN / IGO indicators portals (WHO, FAO AQUASTAT/FRA/EMPRES-i, UNAIDS, UNDP HDR, UN-Water SDG 6, WTO, ITC Trade Map/MacMap, WITS, UIS, UN Tourism, WFP HungerMap, and others).
- **80 German catalogs**, including **62** scientific repositories, plus IOER Monitor, SMARD, SurvStat@RKI, Thru.de, IPB MassBank, and the FAIRagro Search Hub.
- **66 French catalogs**, including **42** geoportals (**31 mviewer**, **9 Isogeo** OpenCatalogs) and the ESGF IPSL CoG node.
- **74 UK catalogs**, including **55** scientific repositories, **8 MetadataWorks Metadata Browser** (`mwmb`) catalogues (SDR UK, Genomics England, HASP, Research Data Scotland, Nottingham City Data Connector, and NHS SDE catalogues for London, East Midlands, and Kent/Medway/Sussex), plus Cefas, UK EPB, National Library of Scotland Data Foundry, Scottish Parliament open data, and the ESGF CEDA Metagrid.
- **36 Canadian catalogs**, including **24** geoportals (**14 ArcGIS Hub**, **6 Geocortex** provincial and municipal viewers, plus Manitoba Land Initiative, PEI GIS, and a Shawinigan Isogeo OpenCatalog) and the Toronto Matter Lab ioChem-BD node.
- **27 machine-learning catalogs**, including Zindi, AIcrowd, SIGNATE, Grand Challenge, CodaLab/Codabench, and **7 Chinese** platforms (Baidu AI Studio, BAAI, OpenXLab, DataFountain, HeyWhale, OpenI, WiseModel).
- **59 indicators catalogs**, including African regional systems (ECOWAS, SADC, AfCFTA, BCEAO, BEAC, African Trade Observatory), Latin American trade observatories (ALADI, MERCOSUR, SIECA, Pacific Alliance), ASEAN Energy Database System, and EU Access2Markets / TARIC / Easy Comext.
- Geoportal products: **34 mviewer** (Brittany, Rennes Métropole, Géo2France, Santégraphie, GeoRhena, and Slovak regions), **15 Geocortex** (Canada, Australia, US), **10 Isogeo** OpenCatalogs (French départements plus Shawinigan), **3 openEO** backends, **2 QGIS Server** catalogs, plus **17 Romanian** municipal GIS viewers and **7 Saudi** municipal/regional geoportals.
- **17 Irish catalogs** (CKAN open data, ArcGIS Hub county geoportals, Oireachtas and EPA APIs) and **13 Portuguese** municipal geoportals and CKAN sites.
- **17 scheduled** polar / Arctic / Greenland catalogs pending live promotion (SIOS, NunaGIS, Asiaq, PGC FRIDGE, GTN-G, WGMS, and related hosts).
- Discovery fingerprints and harvest recipes for mviewer, Isogeo, Geocortex, QGIS Server, openEO, and MapGIS IGServer (`docs/discovery-geoportals.md`, `docs/harvest-geoportals.md`, `docs/harvest-earthdata.md`, `docs/agents/discover.md`).



### Changed

- Recategorized Embrapa GeoInfo (`geoinfodadosembrapabr`) from open data to geoportal.
- Discovery and harvest guides treat `radar`, `yoda`, `dhis2`, `ipums`, `openaire`, and `symbiota` as published `software.id` values (no longer `custom` placeholders), and index mviewer, Isogeo, Geocortex, QGIS Server, openEO, MapGIS IGServer, Breedbase, Tripal, VEuPathDB, MassBank, ioChem-BD, and ESGF in the same recipes.
- Documentation navigability and harvest depth: generated [software-index.md](docs/software-index.md) (including an `apidetect` column); split geoportal and scientific discovery mega-pages; split scientific harvest into IRs ([harvest-scientific.md](docs/harvest-scientific.md)) vs domain stacks ([harvest-scientific-domain.md](docs/harvest-scientific-domain.md)); unique `{#id}` headings (CI fails on combined software H2s, stale auto-slug links, and a stale index file); custom/host-collision/STAC/DSpace/Drupal playbooks; agent indexes link the software index instead of pasting every probe; harvest-output recipe schema (not a reaper contract); CI test `tests/test_docs_software_coverage.py`. Record-count contract: [exports.md](docs/exports.md#record-counts).
- Retagged **25** existing catalogs onto new or corrected software IDs, including **7** openEO backends from `stacserver`, **4** Isogeo OpenCatalogs from IsiGéo (`isigeo`), **3** QGIS Server sites from MapServer, plus ESGF, ioChem-BD, and VEuPathDB retags from `custom`.
- IsiGéo (`isigeo`) software description now distinguishes it from Isogeo (`isogeo`), the French GIS metadata SaaS.
- Refreshed metadata on **871** existing catalogs; HTTP-verified endpoints and `api: true` written onto **716** records. Marked **10** catalogs inactive and **1** deprecated.
- Regenerated dataset exports: **19,140** catalog records (entities); **223** software definitions; **17** scheduled (**19,157** in `full.jsonl`). Quality regression baseline refreshed after the catalog additions.



### Fixed

- Quality regression after the v1.14.0 catalog imports: completed owner, coverage, and API metadata so integrity CRITICAL/IMPORTANT counts are back to zero, and refreshed `dataquality/baseline_counts.json`.



### Removed

- **89 catalog entries** removed after v1.14.0 as duplicate recategorized records (mostly US Federal/Other geoportals and ArcGIS Hub copies, plus Ukraine, Iceland, Syria, Brazil IPT, and World placeholders).



## [1.14.0] - 2026-08-21

**GitHub Release**: [v1.14.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.14.0) - Published August 21, 2026

### Added

- **702 net new catalog entries**; registry source now **18,420** entities (0 scheduled) across **217** country/territory folders, including a first entity root for **Grenada (GD)**.
- **19 software definitions**; software catalog now **211** platforms: MapServer, MapTiler Server, gvSIG Online, deegree, VertiGIS WebOffice, GeoMedia WebMap, disy Cadenza, FAIR Data Point, Idra, CONTENTdm, Omeka S, Fedora, OPUS, RADAR (`radar`), Symbiota (`symbiota`), DHIS2 (`dhis2`), Yoda (`yoda`), OpenAIRE (`openaire`), and IPUMS (`ipums`).
- **20 DHIS2** national HMIS/indicator portals (Bangladesh, Benin, CAR, Djibouti, Ethiopia, Ghana, Kenya, Malawi, Nigeria, Palestine, Rwanda, Sierra Leone, Somalia, South Sudan, Chad, Tanzania, Uganda, Zambia). Retagged Nepal HMIS from `custom`.
- **33 OpenAIRE** Explore gateways (EU university alliances and thematic hubs). Retagged 2 existing OpenAIRE gateways from `custom`.
- **58 Symbiota** biodiversity collection portals from the [official Symbiota directory](https://symbiota.org/symbiota-portals/). Retagged Ecuador BNDB and Illinois Natural History Survey from `custom`.
- **6 RADAR** research-data repositories (ÖAW Datathek, RADAR-BB, KonDATA, WueData, OstData, FoDaSi) and **4 Dutch Yoda** data-publication platforms (Tilburg, Leiden, VU, WUR), plus Utrecht Yoda retagged from `custom`.
- **9 DSpace 7** institutional / research-data repositories (Kyoto KURENAI, Alicante RUA, THM data.THM, JLU Giessen JLUpub, Imperial Spiral, Toronto TSpace, University of Aruba, UMass Amherst ScholarWorks, University of Rzeszów RDB).
- **2 IPUMS** collections (CDOH, MEPS). Retagged **12** existing IPUMS collections from `custom`; remapped **6** Albanian U-CRIS portals to `dspacecris`.
- **205 US catalogs** in the first wave, including **143** geoportals (**90 ArcGIS Hub**, **26 ArcGIS Server**, **12 MapServer**), plus later Symbiota and IPUMS scientific/microdata additions.
- **81 German catalogs**, including **16 QWC2** viewers, **12 Mapbender** geoportals, **10 OPUS** publication servers, **10 disy Cadenza** environmental geoportals, **7 VertiGIS WebOffice** city plans, **7 MapServer**, **6 deegree** xPlanBox/ISK services, **5 RADAR**, and **4 Fedora** CLARIN language-resource repositories.
- **52 QWC2** geoportals (Germany, Switzerland, France, Latvia, Austria, Czechia, and others).
- **45 MapServer** geoportals (USGS MRDATA, MSC GeoMet, Buenos Aires city map, Québec flood zones, INGV Vesuvius, CIMEC, and others).
- **34 Ukrainian catalogs**, including **12 municipal CKAN** open data portals (Kyiv, Kharkiv, Odesa, Vinnytsia, Kryvyi Rih, Mariupol, and others).
- **33 FAIR Data Point** metadata catalogs (Health-RI and Dutch university medical centers, Spanish research FDPs, EJP-RD / EGA / EATRIS / INFRAFRONTIER, SPHN, FAIRVASC, and the EJP-RD Virtual Platform index).
- **25 Chinese catalogs**, including **24** municipal and provincial public-data open platforms.
- **21 Esploro** research repositories and **18 InvenioRDM** repositories (CERN, IAEA NDS, CaltechAUTHORS, BAOBAB, Imperial Helix, and others).
- Scientific coverage: **21 DSpace**, **14 Elsevier Digital Commons**, **10 Fedora**, **10 OPUS**, **6 PHAIDRA**, plus UAE, Albania U-CRIS, and Georgian repositories.
- Geoportal products: **13 Mapbender**, **11 VertiGIS WebOffice**, **10 Cadenza**, **9 deegree**, **8 NextGIS Web**, **7 gvSIG Online**, **5 MapTiler Server**, **2 GeoMedia WebMap**.
- Open data and indicators for Albania, Georgia, the UAE, Iceland, Maldives, Bahamas, Barbados, Syria, Tajikistan, and Caribbean OECS/ECCB.
- CONTENTdm software definition and two dataset catalogs (Stats NZ Digital Library, IU Climate Data Indianapolis). Omeka S (`gisiuedu` retag, Gouda Tijdmachine). Idra federation platform and **4 inactive** Idra catalogs.
- MapTiler Server geoportals: San Francisco, Martínez de la Torre, EMERCOM Atlas tiles, Zurich Airport DDS, and CGC Slovakia.
- HTTP-verified default API probes for GeoMapFish, GET SDI Portal, REDATAM, SciCat, MapStore, Open SDG, SuperMap iServer, gvSIG Online, InGrid, ERDAS APOLLO, Drupal JSON:API, ICAT OAI-PMH, CoGIS/eLiteGIS REST, GIN/Gogs, OSF JSON:API, Samvera/Hyrax, Semantic MediaWiki, Ensembl, PHAIDRA, MapTiler Server, MyTardis, and NYU Data Catalog, written onto `endpoints[]` only when a GET succeeds.
- Catalog discovery guides (Google / Censys / Shodan / FOFA), per-platform queries, agent/LLM client setup, fingerprints for remaining `software.id` values, [docs/enrichment.md](docs/enrichment.md), [docs/apidetect.md](docs/apidetect.md), [docs/liveness.md](docs/liveness.md).
- Harvest guides for crawling **datasets** from catalog APIs (`docs/harvest.md` and related pages). Agent checklist: `docs/agents/harvest.md`.
- Published docs for quality issue codes, vocabularies, scheduled promotion, releases, Re3Data enrichment, CKAN sync, CLI, software taxonomy, and JSON-LD/DCAT export mapping.



### Changed

- Harvest/discovery docs treat `radar`, `yoda`, `dhis2`, `ipums`, `openaire`, and `symbiota` as published `software.id` values. Corrected the scheduled-queue count in `ai-consumers.md`. Filled harvest indexes in `llms.txt` and `when-to-use.md`.
- Cleared the scheduled queue (**80** promoted, **8** removed in the first wave; later **67** Symbiota/DSpace promotions). `data/scheduled/` is empty.
- Recategorized **199** misplaced catalogs (**140** from `Unknown/`, **40** from `World/`) into country folders (largest batches: United States, United Kingdom, Japan, Canada, Germany).
- Refreshed metadata on **270** existing catalogs (179, then 91 more for IPUMS/OpenAIRE/Yoda/DHIS2 retags and the Symbiota / RADAR / DSpace wave).
- Drupal software definition now matches WordPress: `has_api: Yes` and `custom_api: Yes`. Quality-fixer `infer_endpoints` helpers probe `apidetect` URL maps over HTTP and write only endpoints that respond.
- Documented platforms that must not get guessed API paths (`NO_STANDARD_PROBE`).
- Regenerated dataset exports: **18,420** catalog records (entities); 211 software definitions; 0 scheduled.
- Quality regression baseline refreshed after the catalog additions (`dataquality/baseline_counts.json`).



### Removed

- **7 catalog entries** removed (placeholder or private Unknown/World geoportals: numeric hosts, `geomapmaker.online`, `geonode.hydrotechsolutions.biz`, `kmkgis.com`, `maps.dsm.city`, and `qwc2.thelabsv.org`).



## [1.13.0] - 2026-08-20

**GitHub Release**: [v1.13.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.13.0) - Published August 20, 2026

### Added

- **1,442 net new catalog entries**; registry source now **17,718** entities (0 scheduled).
- **44 software definitions**; software catalog now **192** platforms.
- Docusaurus documentation site (`website/`) publishing `docs/` to GitHub Pages at `https://datenoio.github.io/dataportals-registry/`, with internals docs for humans and agents (query, contribute, OpenSpec).
- Catalog discovery instructions for humans (`docs/discovery.md`) and coding agents (`docs/agents/discover.md`).
- Relocated working notes `geoseer-analysis.md`, `metadata-quality.md`, and `trust_score_methodology.md` from `docs/` to `devdocs/`.
- **546 US catalogs**, including **213** geoportals (ArcGIS Hub/Server, MangoMap), **129** scientific repositories (**57 Elsevier Digital Commons**, **27 DSpace**), **121** state and local indicators catalogs (including **6 IBIS-PH**), and **79** open data portals (including Socrata).
- **197 Japanese catalogs**, including **166 わが街ガイド (**`wagmap`**)** municipal and prefectural geoportals, **15 GC Navi** viewers, national GSI/MLIT/JAXA geoportals, and PLATEAU VIEW on Re:Earth (Saitama City and Osaka City).
- **178 Chinese catalogs**, including **109** municipal and provincial open data portals, **48 Tianditu** geoportals (national, provincial, and municipal, including 8 Guangdong and 8 Henan city viewers plus Chengdu), **9** Inspur oPortal sites, national indicators (Customs, PBOC, SAFE, ChinaBond, exchanges), and microdata (CFPS, CHARLS, NBS, CNSDA).
- **98 German catalogs**, including **34 Masterportal** community-gallery geoportals, **17 cardo** viewers, **13 NOL-IS** municipal portals, **6 map.apps**, and **5 GENESIS-Online** statistical databases.
- **76 GeoMapFish geoportals**, mostly Swiss cantonal and Vaud geocommunes viewers, plus Liechtenstein, Saint-Pierre (Réunion), Grand Châtellerault, and Pro Natura.
- **56 Turkish municipal geoportals**: **20** NetGIS Server / KEOS city guides, **12 GiSoftGis**, **7 Sampaş WebGIS**, and **3 BelsisIMS**, after live checks against vendor reference lists.
- **32 NADA microdata catalogs** (national statistical archives in Africa, Latin America, and Asia, including AFRISTAT, LSB Lao, Lesotho BOS, ENADA, LISGIS, and INE Honduras).
- **30 Greek geoportals**: **25 GET SDI Portal** municipal and regional viewers (Crete, Heraklion, Chania, Corfu, Piraeus, DAFNI island SDI, Central Macedonia, HNMS Climatic Atlas, and others) and **4 GIS4Smart** Epirus municipal viewers.
- **26 Brazil geoportals** from INDE geoservices and related SDI lists (ANATEL, SGB/CPRM, IPHAN, IBGE Censo 2022, FUNAI, IDE-MS, IDEA-SP, Minas Gerais, Fortaleza, IDE Bahia, Projeto Brumadinho, IDE-DF) plus **22 MapBiomas** land-cover platforms across Brazil, Latin America, and Antarctica.
- **24 Italian catalogs**, including Regione Marche and Calabria CKAN, Napoli and Modena open data, Liguria/Calabria/Basilicata RSDI, AGEA, and **6 MapStore** geoportals (Bolzano, Genova, Arno basin, Toscana).
- **18 ERDAS Apollo** image-catalog geoportals (Madrid, Aragón, BRIN SpaceMap, Sachsenforst, CONABIO, and others).
- **16 MapStore** geoportals (Italy, Portugal Azores municipalities, CRAIG, Moldova GEODATA, Austro Control, Regionalverband Ruhr).
- **16 Seoul Open Data Plaza** district catalogs (Jongno-gu through Seocho-gu).
- **5 Czech LKOD** open data catalogs (ČHMÚ, Liberec, Zlín, Ústecký kraj, and Orlová).
- **12 SciCat** scientific catalogs (ESS, MAX IV, ALS, DESY, RFI, HZDR, ILL) and **7 FAIRDOM-SEEK** instances (FAIRDOMHub, ELIXIR Belgium, IBISBA, LiSyM, Leipzig Health Atlas, MeDIZ.Rostock, ArmLifeBank).
- **10 Omega-PSIR** Polish scientific catalogs that publish research datasets, **10 Axiom Data Science Portal** catalogs (IOOS, MBON, CeNCOOS, SCCOOS, CalOOS-related, AOOS, SoundCoop, ADAC), and **7 InvenioRDM** repositories (Münster, Tübingen, Freiburg, Bamberg, KTH, plus existing CU Anschutz retag).
- **9 ActiveMap GIS** geoportals in Russia and Kirov Oblast GP Atlas; **3 Geometa** GIS OGD portals (Omsk, Murmansk, Tyumen); EverGIS Online.
- **3 SuperMap iPortal** geoportals: SuperMap Online, the official iPortal demo, and the Heilongjiang Tianditu iPortal resource catalog.
- **3 Copernicus DHuS** national Sentinel catalogs: Finland FINHub, Greece Hellenic National Sentinel Data Hub, and Poland IMGW Copernicus hub.
- Additional catalogs for **Canada** (British Columbia, Ontario, Nunavut geoportals; CMHC housing-market indicators), **Nicaragua**, **Venezuela**, **Mongolia**, **Azerbaijan**, **United Kingdom** (verified geoportals promoted from scheduled), and Moscow city GIS, open data, and budget sites.
- Promoted **22 verified catalogs** from scheduled to entities after live checks, including UK geoportals, DataLad catalogs and hubs, GIS OGD portals for Omsk, Murmansk, and Tyumen, UFMG Projeto Brumadinho GeoNode, IDE-DF ArcGIS Server, and the Slovak GeoMINV geoportal.
- Software definitions for shared geoportal products: わが街ガイド (`wagmap`), GC Navi (`gcnavi`), Re:Earth (`reearth`), GET SDI Portal (`getsdiportal`), GIS4Smart (`gis4smart`), GeoMapFish (`geomapfish`), MapBiomas (`mapbiomas`), NOL-IS (`nolis`), mf-geoadmin3 (`mfgeoadmin3`), cardo (`cardo`), map.apps (`mapapps`), InGrid (`ingrid`), MangoMap (`mangomap`), Copernicus DHuS (`copernicusdhus`), MapStore (`mapstore`), Masterportal (`masterportal`), SuperMap iPortal (`supermapiportal`), Tianditu (`tianditu`), NetGIS Server (`netgisserver`), Sampaş WebGIS (`sampaswebgis`), GiSoftGis (`gisoftgis`), BelsisIMS (`belsisims`), CoGIS (`cogis`), GP Atlas (`gpatlas`), Geonomics (`geonomics`), DATUM GIS (`datumgis`), InGeo (`ingeo`), Farvater GIS OGD (`farvatergisogd`), EverGIS (`evergis`), Geometa (`geometa`).
- Software definitions for shared scientific, open data, and indicators products: NYU Data Catalog (`nyudatacatalog`), Axiom Data Science Portal (`axiomportal`), SciCat (`scicat`), FAIRDOM-SEEK (`seek`), Open Science Framework (`osf`), GIN (`gin`), PHAIDRA (`phaidra`), Seoul Open Data Plaza (`seoulopendataplaza`), Our Open Data (`ouropendata`), MODA Open Data Platform (`modaopendata`), LKOD (`lkod`), JDOP (`jdop`), GENESIS-Online (`genesisonline`), IBIS-PH (`ibisph`).



### Changed

- Moved the GitHub repository from `commondataio/dataportals-registry` to `datenoio/dataportals-registry`. Old GitHub URLs redirect.
- Cleared the scheduled queue (22 promoted, 31 removed). `data/scheduled/` is now empty.
- Recategorized **252** misplaced catalogs, mostly US state, Federal, Other, Unknown, and World path corrections (including a large Oregon `.org` geoportal batch that belonged in other states; NPGeo Corona → Germany; MLIT data hub → Japan; IGG-CIGEO Hub → Nicaragua; GRID Nigeria GeoNetwork → Nigeria).
- Recategorized catalog types where needed (THREDDS/OPeNDAP and academic repositories → scientific; Lexington/Louisville → open data; Maine public health → indicators).
- Refreshed metadata on **485** existing catalogs.
- Retagged 15 Japan geoportals from custom to わが街ガイド (`wagmap`), Shizuoka Prefecture GIS to GC Navi, and PLATEAU VIEW to Re:Earth.
- Retagged seven CoGIS Portal catalogs from eLiteGIS to CoGIS and pointed `link` at the portal catalog. eLiteGIS REST endpoints are kept.
- Retagged RAE GeoPortal and Thessaloniki SDI to GET SDI Portal; Arkhangelsk forest dispatcher, Komi geoportal, and GIS OGD sites onto GP Atlas / Geometa; RGIS Novosibirsk region and Yamal ЕКС to CoGIS.
- Reclassified nine Kazakhstan regional geoportals from custom to Geonomics, and four Russia geoportals previously tagged custom to NextGIS Web, ORBISMap, and DATUM GIS.
- Reclassified custom catalogs onto existing and new shared-product IDs across geoportals (GeoMapFish, MapBiomas, NOL-IS, mf-geoadmin3, cardo, map.apps, InGrid, MangoMap, Copernicus DHuS, MapStore, Masterportal), scientific repositories (NYU Data Catalog, Axiom, SciCat, FAIRDOM-SEEK, OSF, GIN, PHAIDRA, DSpace, Dataverse, Hyrax, InvenioRDM, DataONE), and open data portals (Seoul Open Data Plaza, Our Open Data, MODA, LKOD, JDOP, CKAN, OpenDataSoft).
- Retagged three Taiwan MODA catalogs (Taoyuan URL updated from dead `data.tycg.gov.tw`), Prague open data from CKAN to LKOD, and Shizuoka/Ehime/Kakegawa from CKAN to Our Open Data.
- Merged the duplicate Zhejiang provincial JDOP catalog `datazjgovcn` (`data.zj.gov.cn`, which redirects to `data.zjzwfw.gov.cn`) into `datazjzwfwgovcn`.
- Regenerated dataset exports: **17,718** catalog records (entities); 192 software definitions; 0 scheduled.



### Fixed

- Rehomed four Ohio geoportals that were filed under the wrong place: CAGIS Open Data Hub (`data-cagisportal.opendata.arcgis.com`) from Unknown/California, Lorain County GIS Open Data from California, Butler County Auditor GIS REST from Oregon, and NEORSD GIS REST from South Dakota.



### Removed

- **16 catalog entries** removed (ArcGIS Hub templates and copies, Socrata demo sites, duplicate or inactive Hawaii GIS endpoints, and the duplicate Zhejiang JDOP catalog `datazjgovcn`).
- Dropped **31 scheduled catalogs** that timed out, returned 403, required login for listing, or could not be verified as a public catalog: Turkish municipal Sampaş WebGIS and GiSoftGis city guides, remaining Brazilian INDE candidates, several Russian GIS OGD/InGeo/CoGIS sites (including Terrascop, Yakutsk, and Bashkortostan), ATRIS, DataLad Edu Hub, and the Sainsbury Wellcome Centre GIN instance.



## [1.12.0] - 2026-08-18

**GitHub Release**: [v1.12.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.12.0) - Published August 18, 2026

### Added

- **1,304 net new catalog entries** (1,318 YAML files added; 14 removed); registry source now **16,276** entities (1 scheduled).
- **166 Polish eWMAPA** county and city geoportals, plus **91 Swedish EntryScape** open data catalogs and **62 Lizmap** geoportals (mostly French).
- **151 CKAN** open data portals, including **80 Thai** government catalogs and **34 Indonesian** Satu Data sites.
- **73 GBIF IPT** scientific catalogs, **59 Chinese InstDB** research-data repositories, **32 Japanese data eye** municipal portals, and **25 Chinese Inspur oPortal** sites.
- **101 indicators catalogs**, including **29 Open Data for Africa / Knoema** portals, **18 Datawheel** observatories, and additional national statistical systems.
- **26 microdata catalogs**, including **19 REDATAM** census/survey sites, with first entity roots for **Aruba (AW), Cayman Islands (KY), and Montserrat (MS)**; Kosovo (**XK**) ASKdata recategorized from Serbia.
- Scientific and geospatial coverage: **25 WMO WIS 2.0 in a box** nodes, **21 DataONE** repositories, **20 NASA GES DISC OPeNDAP/Hyrax** endpoints, **22 NextGIS Web** geoportals, **17 Japanese WEKO3** repositories, and **12 rasdaman** datacube services.
- **6 API catalogs** (Tallinn, Estonia RIHA and X-tee, Latvia VISS, Malaysia Kijang, Taiwan TDX) plus additional ArcGIS Hub/Server (50), OpenDataSoft (22), JKAN (14), and Piveau (8) sites.
- **12 software definitions**: Micka, Knoema, REDATAM, Copernicus Data Stores, data eye, Gipuzkoa Irekia, Liferay, OGD Platform India, Inspur oPortal, Piveau, SEU-e, and Ensembl.



### Changed

- Recategorized misplaced catalogs: Lithuania SDG ArcGIS hubs (`Unknown` → `LT/Federal`), American Samoa GIS (`US-AR` → `US-AS`), Bakersfield GIS (`US-DC` → `US-CA`), St. Petersburg stats (`US-TN` → `US-FL`), Guam geoportals (`US/Federal` → `US-GU`), Northern Mariana BECQ (`US-CA` → `US-MP`), Dazhou open data (`CN-NX` → `CN-SC`), and Kosovo ASKdata (`RS` → `XK`).
- Reassigned software IDs on existing records after new platform definitions: Liferay (104), Knoema (41), OGD Platform India (37), SEU-e (18), REDATAM (16), Data Fair (12), Gipuzkoa Irekia (7), oPortal (6), Micka (5), Piveau (4), and others.
- Refreshed metadata (names, links, endpoints, API status) across **327** existing catalogs, including large Spanish and Indian batches.
- Regenerated dataset exports: **16,276** catalog records (entities); 148 software definitions; 1 scheduled.



### Removed

- **14 catalog entries** removed (inactive, duplicate, or replaced), including misplaced WIS 2.0 nodes, US ArcGIS Hub copies, and retired Chinese open-data URLs.



### Fixed

- Quality regression baseline now matches current `analyze-quality` output after the v1.11.0 catalog additions.
- Pin `pyorc<0.11` on Python 3.9 so CI can install `iterabledata` without building dropped 3.9 wheels.
- Make `tests/test_schema_parity.py` collect on Python 3.9 (`from __future__ import annotations`).
- Allow CKAN, WordPress, OpenDataSoft, and Drupal to use additional catalog types they actually host (geoportals, scientific, indicators).



## [1.11.0] - 2026-08-17

**GitHub Release**: [v1.11.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.11.0) - Published August 17, 2026

### Added

- **444 net new catalog entries** (450 YAML files added; 5 existing records recategorized or replaced); registry source now **14,972** entities (1 scheduled).
- **64 THREDDS** scientific catalogs, including **48 ESGF** climate-data nodes (DKRZ, NASA NCCS, LLNL, CMCC, DIAS Japan, CEDA, and others).
- **49 indicators catalogs**, including national SDG portals, statistical databases, and central-bank, health, and finance indicator systems.
- New catalogs across 64 countries, including **CKAN** (28), **ArcGIS Hub/Server** (39), **Dataverse** (11), **GeoNetwork** (10), **OpenDataSoft** (10), and additional DKAN, Figshare, Pure, and ERDDAP sites.
- **6 metadata catalogs** (including HDA Belgium, I14Y Switzerland, LETZDATA Luxembourg) and **8 API catalogs** (including Datafordeler, Digitraffic, GUS API, Brønnøysund).
- **Apache Superset** software definition (`data/software/indicators/superset.yaml`) with catalog-type mapping in `scripts/constants.py`.



### Changed

- Recategorized or replaced five existing catalogs: Flanders VMM portal (`opendatawsevlaanderenbe` → `opendatawewisvlaanderenbe`), Olomouc geoportal (`EU/CZ-71` → `CZ/CZ-71`), Bordeaux Métropole (`opendatabordeauxmetropolefr` → `datahubbordeauxmetropolefr`), Incheon iMap (`KR-11` → `KR-28`), and Muntinlupa GIS (`muntinlupacitywebgis1com` → `cgismuntinlupacitygovph`).
- Refreshed metadata for selected Brazilian, Estonian, Italian, Korean, Liechtenstein, Maltese, Montenegrin, and Portuguese catalogs (URL/name updates; some status and software corrections).
- Regenerated dataset exports: **14,972** catalog records (entities); 136 software definitions; 1 scheduled.



## [1.10.0] - 2026-08-16

**GitHub Release**: [v1.10.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.10.0) - Published August 16, 2026

### Added

- **92 net new catalog entries** (95 YAML files added, 3 recategorized); registry source now **14,528** entities (0 scheduled).
- **39 Open Data for Africa** indicators catalogs (country portals plus the continental `dataportal.opendataforafrica.org`), covering many previously missing African countries.
- **15 REDATAM / RpWebEngine** microdata catalogs across Latin America and the Caribbean.
- National statistics and open data portals for countries and territories with little or no prior coverage, including first entity roots for **CF, DJ, ER, GQ, GW, MC, SD, SM, ST, SZ, TL, TM, VC** (plus new Andorra, Bhutan, Brunei, Hungary, Iran, Iraq, Jordan, Liechtenstein, Monaco, Mongolia, Oman open data, Palau indicators, Romania TEMPO, San Marino, Timor-Leste, Turkmenistan, and others).
- Caribbean OECS geoportal (`gis.oecs.int`) and Haiti data search engine (`ayitistats.org`).
- Language and geography reference support for new coverage: Turkmen (`TK`) in `data/reference/langs.csv` / `langs.tsv`; country entries and domain maps for Eritrea, Eswatini, Monaco, Timor-Leste, and Turkmenistan in `scripts/constants.py`.



### Changed

- Regenerated dataset exports: **14,528** catalog records (entities); 135 software definitions; 0 scheduled.
- Recategorized three existing catalogs: New Caledonia `data.gouv.nc` (`FR/FR-NC` → `NC/Federal`), OPT maps portal (`opendata` → `geo`), and NZ PAM geodata (`opendata` → `geo`).
- Refreshed metadata for Pacific SPREP country portals and selected Australian, Oman, Tajikistan, Samoa, and Minnesota entries (including HTTPS/name updates; Minnesota state portal marked deprecated; Samoa MNRE RIO portal marked inactive).
- Extended TLD-to-language defaults (`.sz` → English, `.mc` → French, `.tl` → Portuguese, `.tm` → Turkmen).



## [1.9.0] - 2026-08-10

**GitHub Release**: [v1.9.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.9.0) - Published August 10, 2026

### Added

- Canonical `owner.type` vocabulary (`data/reference/owner_types.yaml`) with synonym map and quality rules (`OWNER_TYPE_NONCANONICAL` / `INVALID_OWNER_TYPE`).
- Path/country consistency check (`PATH_COUNTRY_MISMATCH`) with allowlisted multinational roots.
- OpenSpec proposals for owner-type/path consistency and endpoint quality priority recalibration.



### Changed

- Regenerated dataset exports and quality reports after integrity cleanup: **14,436** catalog records (entities); 135 software definitions; 0 scheduled.
- Normalized **240** non-canonical `owner.type` values to the canonical vocabulary (e.g. `University` → `Academy`, `Private` → `Business`).
- Corrected path/country placement and metadata for misfiled catalogs (e.g. OpenSLR → `World/`, SoDaNet → `GR/`, SAERI → `FK/`, Gibraltar geoportal → `GI/`, New Caledonia SPREP portal → `NC/`, Italian cadastre geoportal → `IT/`, ITIE Sénégal → `SN/`; Esri China HK and Uruguay INE metadata aligned with path).
- Recalibrated quality priorities so integrity failures remain CRITICAL/IMPORTANT for CI while enrichment-track endpoint gaps stay MEDIUM/warning-only.
- Added missing runtime dependencies to `requirements.txt`; aligned catalog-type keys and re3data HTML parsing with tests.



### Fixed

- Cleared all **CRITICAL** and **IMPORTANT** integrity-track quality issues (remaining open issues are MEDIUM enrichment-track `SOFTWARE_EXPECTED_ENDPOINTS_MISSING_`* only).
- Resolved `DUPLICATE_RECORD_ID` collisions (kept one record or renamed distinct same-domain services such as GeoServer vs IPT).
- Resolved `DUPLICATE_LINK_NORMALIZED` pairs (29 groups): kept preferred keepers (https / non-www / non-Unknown), merged useful metadata, deleted www/duplicate copies.
- Fixed `PATH_COUNTRY_MISMATCH`, `OWNER_LOCATION_SUBREGION_REQUIRED`, `COVERAGE_NORMALIZATION`, and `API_STATUS_MISMATCH` findings.



### Removed

- Consolidated duplicate catalog YAML entries (duplicate ids and normalized-link twins), net reducing the registry from 14,470 to **14,436** entities.



## [1.8.0] - 2026-06-17

**GitHub Release**: [v1.8.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.8.0) - Published June 17, 2026

### Added

- **124 net new catalog entries** (560 added, 460 removed vs v1.7.0); export snapshot: **14,470** catalog records (entities).
- Quality regression guard (`tests/test_quality_regression.py`) and CI job to prevent quality-issue count regressions.
- Software taxonomy discovery guidance in `README.md` (`category`, `subtype` fields).
- Agent and governance documentation links (`llms.txt`, `DATASHEET.md`, `CITATION.cff`, `SECURITY.md`, `CODE_OF_CONDUCT.md`).
- Expanded `devdocs/quality-fix-workflow.md` and API detection regression tests.



### Changed

- **3,312 catalog entries updated** with refreshed metadata; regenerated datasets and quality reports.
- Export snapshots: 14,470 catalog records in `catalogs.jsonl` / `full.jsonl`; 135 software definitions; 0 scheduled.
- Builder, apidetect, enrichment, and fix scripts improved; scope boundary documented in `AGENTS.md`.



### Removed

- **460 catalog entries** removed (inactive, duplicate, or consolidated).



## [1.7.0] - 2026-02-24

**GitHub Release**: [v1.7.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.7.0) - Published February 24, 2026

### Added

- **1,647 new catalog entries** (net from v1.6.0); export snapshot: **14,346** catalog records (entities).



### Changed

- **3,432 catalog entries updated** with refreshed metadata; regenerated datasets and quality reports.
- Export snapshots: 14,346 catalog records in `catalogs.jsonl` / `full.jsonl`; 136 software definitions; 0 scheduled (all promoted or removed).



### Removed

- **3,472 catalog entries** removed (inactive, duplicate, or consolidated).



### Fixed

- Data quality rules and fixes (including API status mismatch handling).
- Subregion name/ID mismatch fixes (`fix_subregion_name_id_mismatch.py`).



## [1.6.0] - 2026-02-21

**GitHub Release**: [v1.6.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.6.0) - Published February 21, 2026

### Added

- **95 new catalog entries** (including Community Statistics Yukon — community-statistics.service.yukon.ca).



### Changed

- **156 catalog entries updated** with refreshed metadata and regenerated datasets and quality reports.
- Export snapshots: **12,699** catalog records (entities); 136 software definitions; combined entities + scheduled in `full.jsonl`.



### Removed

- **1 catalog entry** removed.



### Fixed

- Improved API detection reliability; added regression coverage for apidetect.



## [1.5.0] - 2026-02-12

**GitHub Release**: [v1.5.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.5.0) - Published February 12, 2026

### Changed

- Refreshed catalog metadata across entity YAML records and rebuilt generated dataset artifacts.
- Updated export snapshots in `README.md` to reflect the latest dataset counts (12,697 catalogs; 136 software definitions; 677 scheduled; 13,374 combined entities + scheduled records).
- Refined release documentation in `CHANGELOG.md` and `README.md`.



### Removed

- Removed legacy `History.md`; changelog history is maintained in `CHANGELOG.md`.



## [1.4.0] - 2026-02-09

**GitHub Release**: [v1.4.0](https://github.com/datenoio/dataportals-registry/releases/tag/v1.4.0) - Published February 9, 2026

### Added

- **208 new catalog entries** (12,489 total catalogs, up from 12,281)
- **Many new CKAN data catalogs** from ecosystem.ckan.org synchronization
- **Reference data files** for validation and consistency:
  - `data/reference/access_modes.yaml` - Standardized access mode values
  - `data/reference/catalog_types.yaml` - Allowed catalog type values
  - `data/reference/software_ids.yaml` - Comprehensive software ID mappings
  - `data/reference/status.yaml` - Status value definitions
- **New documentation**:
  - `devdocs/quality-fix-workflow.md` - Guide for fixing data quality issues
  - `devdocs/scheduled-to-entities.md` - Process for promoting scheduled entries to entities
  - `docs/metadata-quality.md` - Metadata quality standards and guidelines
- **OpenSpec proposal** for schema allowed values enhancement



### Changed

- **Schema validation enhanced** with allowed values validation for key fields (access_mode, catalog_type, software.id, status)
- **Raw JSONL files restored** - Both compressed (.zst) and uncompressed versions now available
- **Updated entity metadata** across multiple catalog entries
- Rebuilt JSONL/Parquet exports and type/software slices (12,489 catalogs; 134 software platforms; 758 scheduled sources; 12,623 combined records)
- **Documentation improvements**:
  - Enhanced AGENTS.md with OpenSpec workflow instructions
  - Expanded CONTRIBUTING.md with quality fix workflow and scheduled-to-entities process
  - Updated README.md with latest statistics and data export information



### Fixed

- Various metadata gaps and inconsistencies in catalog entries
- Improved data quality through enhanced validation rules



### Removed

- Legacy files cleaned up from repository



## [1.3.0] - 2025-12-10



### Added

- Zstandard-compressed exports for `catalogs.jsonl`, `software.jsonl`, `scheduled.jsonl`, and `full.jsonl` plus a `datasets.duckdb` snapshot for analytics-friendly queries
- New scientific and API catalogs across Switzerland, EU, France, Germany, Great Britain, and Italy (e.g., Agroportal, TechnoPortal HEVS, EarthPortal, W3C Linked Open Vocabularies, BiodivPortal, MATPortal, OLS4)
- New API registry entry for `api.gov.it` and additional international research repositories
- Generated data quality reports in `dataquality/` with helper scripts (`fix_*_issues.py`) for resolving flagged items



### Changed

- Refreshed and expanded metadata for hundreds of catalog records across Americas, Europe, Asia, and Oceania
- Rebuilt JSONL/Parquet exports and type/software slices (12,281 catalogs; 134 software platforms; 749 scheduled sources; 13,030 combined records)
- Simplified CI test invocation to run from the repository root in `tests.yml`



## [1.2.0] - 2025-11-21



### Added

- **1,993 new data catalog records** across multiple countries and regions
- **1,515 ArcGIS Server instances** - massive expansion of geoportal coverage
- **293 World-level catalogs** - international and global data repositories
- **97 French data catalogs** - significant expansion of French open data coverage
- **Geospatial infrastructure expansion**:
  - 83 GeoServer instances
  - 37 GeoNode installations
  - 33 GeoNetwork catalogs
  - 8 Lizmap instances
  - 3 MapProxy instances
  - 2 MapBender instances
- **Open data platforms**:
  - 47 OpenDataSoft instances
  - 42 CKAN portals
  - 5 DKAN installations
- **Scientific data repositories**:
  - 38 Figshare-based repositories
  - 6 DSpace installations
  - 6 NADA microdata catalogs
- **Additional platforms**: 9 THREDDS servers, 5 Drupal-based catalogs, 3 DataFair instances



### Changed

- **363 records updated** with improved metadata
- Updated API endpoints for IPT-based data catalogs
- Enhanced metadata completeness across multiple records
- Improved catalog endpoints and identifiers
- Better geographic and administrative region coverage



### Fixed

- Multiple data errors and inconsistencies
- Metadata gaps in existing records
- Various catalog identifier issues
- Endpoint validation and corrections



### Statistics



#### Record Changes

- **New records**: 1,993
- **Modified records**: 363
- **Deleted records**: 0



#### Software Types (Top 15)

- ArcGIS Server: 1,515
- Custom/Unknown: 89
- GeoServer: 83
- OpenDataSoft: 47
- CKAN: 42
- Figshare: 38
- GeoNode: 37
- GeoNetwork: 33
- ArcGIS Hub: 26
- THREDDS: 9
- Lizmap: 8
- DSpace: 6
- NADA: 6
- Drupal: 5
- DKAN: 5



#### Catalog Types

- Geoportal: 1,726 (86.6%)
- Open data portal: 181 (9.1%)
- Scientific data repository: 68 (3.4%)
- Microdata catalog: 7
- Indicators catalog: 6
- Datasets list: 3
- Metadata catalog: 2



#### Geographic Coverage

**Countries (Top 20)**:

- United States: 1,472
- World-level: 293
- France: 97
- Netherlands: 11
- Unknown/Unspecified: 11
- Germany: 8
- Italy: 8
- South Africa: 8
- Uganda: 7
- United Kingdom: 6
- Belarus: 5
- Colombia: 5
- Hong Kong: 4
- Croatia: 4
- Iceland: 4
- Japan: 4
- Brazil: 3
- Spain: 3
- European Union: 3
- Thailand: 3

**United States - State Breakdown (Top 20)**:

- Minnesota: 54
- California: 51
- Wisconsin: 43
- Ohio: 42
- Texas: 39
- Florida: 34
- Oregon: 34
- Illinois: 26
- Washington: 26
- District of Columbia: 25
- North Carolina: 24
- Virginia: 23
- Pennsylvania: 20
- Utah: 19
- Colorado: 17
- Indiana: 17
- Michigan: 16
- Georgia: 15
- Missouri: 15
- North Dakota: 12

**Regional Coverage**:

- Federal-level records: 1,138
- US state-level records: 500+
- French regions (Île-de-France): 25
- Additional subregional coverage across multiple countries



## [1.1.0] - 2025-11-15



### Added

- Comprehensive data quality analysis tool (`devdocs/analyze_duplicates_and_errors.py`)
  - Detects duplicate UID's and ID's across all records
  - Identifies missing required fields
  - Finds filename mismatches (where `id` field doesn't match filename)
  - Reports empty files and YAML parsing errors
  - Generates detailed reports in JSON, Markdown, and text formats



### Changed

- Updated README.md with data quality and validation section
- Added documentation for analysis tools in `devdocs/` directory



### Fixed

- Identified 7 duplicate ID's (same ID in both entities and software directories)
- Identified 204 records missing required `uid` field
- Identified 63 files with filename mismatches
- Identified 1 empty file requiring attention



## [2024-04-13]



### Added

- Several scientific and geo data catalogs
- Changelog (History.md)



### Fixed

- Malawi geoportal uid
- API endpoint errors
- Schema mistakes and updated validation
- Various catalog identifiers and metadata



### Changed

- Major updates to Finnish data portals
- Updated many scientific data catalogs
- Updated API endpoints for multiple platforms

