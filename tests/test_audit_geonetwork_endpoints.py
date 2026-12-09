"""Tests for scripts/audit_geonetwork_endpoints.py. No test makes a network request."""

import pytest
import yaml

from audit_geonetwork_endpoints import (
    apply_to_file,
    classify,
    follow_chain,
    is_signin,
    remove_endpoints,
)
from dpr.yaml_io import Loader

BASE = "https://geo.example.org/geonetwork"


def _endpoint(etype, url):
    return {"type": etype, "url": url}


def _row(code, location=None, error=None, via="requests"):
    return {"http_code": code, "location": location, "error": error, "via": via}


@pytest.mark.unit
@pytest.mark.parametrize(
    "url, expected",
    [
        (f"{BASE}/signin?node=@@nodeId@@", True),
        ("https://localhost/geonetwork/signin?node=srv", True),
        (f"{BASE}/srv/eng/catalog.signin", True),
        ("https://sso.example.org/cas/login?service=x", True),
        (f"{BASE}/srv/api/records?hitsPerPage=10", False),
        (None, False),
    ],
)
def test_is_signin(url, expected):
    assert is_signin(url) is expected


@pytest.mark.unit
def test_signin_redirect_is_dropped():
    url = f"{BASE}/srv/v2/api-docs"
    results = {url: _row(302, f"{BASE}/signin?node=@@nodeId@@")}
    verdict = classify(_endpoint("openapi", url), results)
    assert verdict["action"] == "drop"
    assert verdict["http_status"] == 302


@pytest.mark.unit
def test_query_404_and_500_are_dropped():
    url = f"{BASE}/srv/eng/q"
    assert classify(_endpoint("geonetwork:query", url), {url: _row(404)})["action"] == "drop"
    assert classify(_endpoint("geonetwork:query", url), {url: _row(500)})["action"] == "drop"


@pytest.mark.unit
def test_500_on_other_types_is_kept_for_review():
    url = f"{BASE}/srv/eng/oaipmh?verb=Identify"
    verdict = classify(_endpoint("oaipmh20", url), {url: _row(500)})
    assert verdict["action"] == "keep"


@pytest.mark.unit
def test_csw_at_rest_api_is_dropped_without_probe():
    url = f"{BASE}/srv/api"
    assert classify(_endpoint("csw202", url), {})["action"] == "drop"


@pytest.mark.unit
def test_redirect_to_working_listing_is_kept():
    url = f"{BASE}/srv/api/records"
    target = f"{url}?hitsPerPage=10&from=1&to=10"
    results = {url: _row(303, target), target: _row(200)}
    assert [hop for hop, _ in follow_chain(url, results)] == [url, target]
    verdict = classify(_endpoint("geonetwork:records", url), results)
    assert verdict["action"] == "keep"
    assert verdict["final_status"] == 200


@pytest.mark.unit
def test_redirect_chain_ending_in_signin_is_dropped():
    url = "http://geo.example.org/geonetwork/srv/eng/portal.opensearch"
    https = url.replace("http://", "https://")
    results = {url: _row(301, https), https: _row(302, f"{BASE}/signin")}
    assert classify(_endpoint("opensearch", url), results)["action"] == "drop"


@pytest.mark.unit
def test_unreachable_and_forbidden_are_kept():
    url = f"{BASE}/srv/eng/portal.opensearch"
    assert classify(_endpoint("opensearch", url), {url: _row(None, error="timeout")})["action"] == "keep"
    assert classify(_endpoint("opensearch", url), {url: _row(403)})["action"] == "keep"


@pytest.mark.unit
def test_curl_result_is_used_for_tls_hosts():
    url = "https://geo.example.org/portal.opensearch"
    verdict = classify(_endpoint("opensearch", url), {url: _row(404, via="curl")})
    assert verdict["action"] == "drop"
    assert verdict["probed_via"] == "curl"


RECORD = """\
access_mode:
- open
description: A long description line that must keep its exact formatting, even past eighty characters wide.
endpoints:
- type: geonetwork:query
  url: https://geo.example.org/geonetwork/srv/eng/q
- type: csw202
  url: https://geo.example.org/geonetwork/srv/eng/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
  version: 2.0.2
- type: opensearch
  url: https://geo.example.org/geonetwork/srv/eng/portal.opensearch
  version: '1.0'
id: geoexampleorg
"""


@pytest.mark.unit
def test_remove_endpoints_keeps_other_lines():
    new_text = remove_endpoints(
        RECORD,
        [
            ("geonetwork:query", "https://geo.example.org/geonetwork/srv/eng/q"),
            ("opensearch", "https://geo.example.org/geonetwork/srv/eng/portal.opensearch"),
        ],
    )
    assert new_text == (
        "access_mode:\n"
        "- open\n"
        "description: A long description line that must keep its exact formatting, even past eighty"
        " characters wide.\n"
        "endpoints:\n"
        "- type: csw202\n"
        "  url: https://geo.example.org/geonetwork/srv/eng/csw?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities\n"
        "  version: 2.0.2\n"
        "id: geoexampleorg\n"
    )


@pytest.mark.unit
def test_remove_all_endpoints_leaves_empty_list():
    text = "endpoints:\n  - type: x\n    url: https://a.example\nid: a\n"
    new_text = remove_endpoints(text, [("x", "https://a.example")])
    assert yaml.load(new_text, Loader=Loader) == {"endpoints": [], "id": "a"}


@pytest.mark.unit
def test_remove_endpoints_rejects_unknown_endpoint():
    with pytest.raises(ValueError):
        remove_endpoints(RECORD, [("openapi", "https://geo.example.org/nowhere")])


@pytest.mark.unit
def test_apply_to_file_dry_run_and_write(tmp_path):
    path = tmp_path / "geoexampleorg.yaml"
    path.write_text(RECORD, encoding="utf-8")
    drop = [("geonetwork:query", "https://geo.example.org/geonetwork/srv/eng/q")]

    assert apply_to_file(path, drop, write=False) == 1
    assert path.read_text(encoding="utf-8") == RECORD

    assert apply_to_file(path, drop, write=True) == 1
    record = yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)
    assert [endpoint["type"] for endpoint in record["endpoints"]] == ["csw202", "opensearch"]
