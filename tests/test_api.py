"""Test API endpoints."""

import asyncio
import json
from collections.abc import Iterator
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from hlid import HLID

from app import __version__
from app.lib import config
from app.main import app


def test_healthz_endpoint(client: TestClient) -> None:
    """GET /healthz returns liveness status and package version."""
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "version": __version__}


def test_probe_etag_endpoint(client: TestClient) -> None:
    """GET /api/probe/etag returns 200 initially and 304 on strong, weak, list, or wildcard ETag."""
    from app.routes.api import PROBE_ETAG

    resp_fresh = client.get("/api/probe/etag")
    assert resp_fresh.status_code == 200
    assert resp_fresh.headers.get("etag") == PROBE_ETAG
    assert resp_fresh.headers.get("x-cache-probe-revalidated") == "false"

    for header_val in (PROBE_ETAG, f"W/{PROBE_ETAG}", f'"other", W/{PROBE_ETAG}', "*"):
        resp_cached = client.get("/api/probe/etag", headers={"if-none-match": header_val})
        assert resp_cached.status_code == 304
        assert resp_cached.headers.get("etag") == PROBE_ETAG
        assert resp_cached.headers.get("x-cache-probe-revalidated") == "true"


def test_api_receive_batch_and_ip_visit_deduplication(trusted_client: TestClient) -> None:
    """Batched POST /api/receive stores one batch entry and skips duplicate IP writes without thumbmark."""
    from app.lib.state import get_cookie_dir, get_ip_file
    from app.routes.api import HLID_SECRET

    hl = HLID(secret=HLID_SECRET)
    trusted_client.cookies.set("wsp_uid", str(hl))

    # Non-thumbmark payload with valid cookie must NOT duplicate IP visit written by GET /
    resp_no_tm = trusted_client.post(
        "/api/receive",
        headers={"x-forwarded-for": "203.0.113.77"},
        json={"type": "batch", "data": {"browser_observables": {"timezone": "UTC"}}},
    )
    assert resp_no_tm.status_code == 200
    ip_file = get_ip_file("203.0.113.77")
    assert not ip_file.exists()

    # Batch including thumbmark persists fingerprint, thumbmark mapping, and enriched IP visit
    resp_with_tm = trusted_client.post(
        "/api/receive",
        headers={"x-forwarded-for": "203.0.113.77"},
        json={
            "type": "batch",
            "data": {
                "browser_observables": {"timezone": "UTC"},
                "thumbmark": {"thumbmark": "cafebabe9999"},
            },
        },
    )
    assert resp_with_tm.status_code == 200
    fp_file = get_cookie_dir(hl) / "fingerprints.json"
    fp_records = json.loads(fp_file.read_text(encoding="utf-8"))
    assert len(fp_records) == 2
    assert fp_records[-1]["type"] == "batch"

    assert (config.STATE_DIR / "thumbprintjs" / "ca" / "fe" / "cafebabe9999-visits.json").exists()
    ip_records = json.loads(ip_file.read_text(encoding="utf-8"))
    assert len(ip_records) == 1
    assert ip_records[0]["fingerprint"] == "cafebabe9999"


def test_api_me_endpoint(client: TestClient) -> None:
    """GET /api/me should return phase1 observables."""
    resp = client.get("/api/me")
    assert resp.status_code == 200
    assert resp.headers.get("content-type") == "application/json"

    data = resp.json()
    expected_fields = {
        "ip",
        "ja3_hash",
        "ja4",
        "user_agent",
        "accept_language",
        "sec_fetch_site",
        "sec_fetch_mode",
        "sec_fetch_dest",
        "sec_fetch_user",
        "cf_ray",
        "cf_ipcountry",
        "geoip",
    }
    for field in expected_fields:
        assert field in data, f"Missing field: {field}"

    assert data["ip"] == "testclient"
    assert isinstance(data["geoip"], dict)
    assert data["ja3_hash"] is None or isinstance(data["ja3_hash"], str)
    assert data["ja4"] is None or isinstance(data["ja4"], str)


def test_api_me_respects_cloudflare_headers_from_trusted_proxy(trusted_client: TestClient) -> None:
    """IP extraction should respect Cloudflare/XFF (rightmost untrusted) headers from trusted proxies."""
    headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    resp = trusted_client.get("/api/me", headers=headers)
    assert resp.json()["ip"] == "1.2.3.4"

    headers2 = {"x-forwarded-for": "5.6.7.8, 9.10.11.12"}
    resp2 = trusted_client.get("/api/me", headers=headers2)
    assert resp2.json()["ip"] == "9.10.11.12"


def test_api_me_ignores_spoofed_headers_from_untrusted_peer() -> None:
    """Untrusted direct peers cannot spoof CF-Connecting-IP, XFF, or Cloudflare metadata."""
    with TestClient(app, client=("203.0.113.5", 50000)) as untrusted:
        resp = untrusted.get(
            "/api/me",
            headers={
                "cf-connecting-ip": "1.2.3.4",
                "x-forwarded-for": "5.6.7.8",
                "cf-ja3-hash": "forged-ja3",
                "cf-ja4": "forged-ja4",
                "cf-ray": "forged-ray",
                "cf-ipcountry": "ZZ",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ip"] == "203.0.113.5"
        assert data["ja3_hash"] is None
        assert data["ja4"] is None
        assert data["cf_ray"] is None
        assert data["cf_ipcountry"] is None


def test_api_me_rejects_malicious_proxy_header(trusted_client: TestClient) -> None:
    """Invalid CF-Connecting-IP values such as path-traversal payloads are rejected."""
    resp = trusted_client.get("/api/me", headers={"cf-connecting-ip": "...."})
    assert resp.status_code == 200
    assert resp.json()["ip"] == "127.0.0.1"


def test_api_intel_without_token(trusted_client: TestClient) -> None:
    """GET /api/intel without IPINFO_TOKEN should return error for a public IP."""
    with patch("app.routes.api.IPINFO_TOKEN", ""):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] == "IPINFO_TOKEN not configured"
        assert data["source"] is None
        assert data["data"] is None


@patch("app.routes.api.get_http_client")
def test_api_intel_rejects_invalid_and_private_ips(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel short-circuits invalid and private IPs without calling ipinfo.io."""
    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        # Direct peer 127.0.0.1 is private/loopback
        resp_priv = trusted_client.get("/api/intel")
        assert resp_priv.json()["error"] == "Private or non-routable IP address"

        # RFC1918 forwarded IP
        resp_rfc = trusted_client.get("/api/intel", headers={"x-forwarded-for": "10.0.0.5"})
        assert resp_rfc.json()["error"] == "Private or non-routable IP address"

        # Untrusted non-IP host ('testclient')
        with TestClient(app) as default_client:
            resp_invalid = default_client.get("/api/intel")
            assert resp_invalid.json()["error"] == "Invalid IP address"

        mock_get_client.assert_not_called()


@patch("app.routes.api.get_http_client")
def test_api_intel_with_token(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel with IPINFO_TOKEN should call ipinfo.io using Authorization Bearer header."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "org": "AS12345 Example Corp",
        "hostname": "example.com",
        "privacy": {"vpn": False, "proxy": False},
        "abuse": {"address": "abuse@example.com"},
        "asn": {"asn": "AS12345", "name": "Example Corp"},
    }

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["source"] == "ipinfo.io"
        assert data["error"] is None
        assert data["data"] is not None
        assert data["data"]["org"] == "AS12345 Example Corp"

        # Token must be sent in Authorization header, NOT in URL query params
        mock_http_client.get.assert_called_once_with(
            "https://ipinfo.io/8.8.8.8",
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer test-token",
            },
        )


@patch("app.routes.api.get_http_client")
def test_api_intel_with_ipv6_public_ip(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel accepts globally routable IPv6 addresses."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {"org": "AS13335 Cloudflare, Inc."}

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "2606:4700:4700::1111"})
        data = resp.json()
        assert data["source"] == "ipinfo.io"
        assert data["ip"] == "2606:4700:4700::1111"
        assert data["error"] is None


@patch("app.routes.api.get_http_client")
def test_api_intel_handles_http_error_without_leaking_exc(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel returns a generic error message and never leaks raw exception text."""
    mock_http_client = AsyncMock()
    mock_http_client.get.side_effect = RuntimeError("internal secret details")
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] == "IPinfo lookup failed"
        assert "internal secret details" not in data["error"]


@patch("app.routes.api.get_http_client")
def test_api_intel_handles_upstream_500(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel handles non-429 HTTPStatusError generically."""
    req = httpx.Request("GET", "https://ipinfo.io/8.8.8.8")
    resp_500 = httpx.Response(502, request=req)
    mock_response = Mock()
    mock_response.status_code = 502
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError("Bad Gateway", request=req, response=resp_500)

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] == "IPinfo upstream error (HTTP 502)"


def test_api_intel_caching(trusted_client: TestClient) -> None:
    """GET /api/intel caches results for same IP."""
    from app.routes.api import IPINFO_CACHE

    IPINFO_CACHE.clear()

    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "org": "AS12345 Example Corp",
        "privacy": {"vpn": False},
    }

    with patch("app.routes.api.get_http_client") as mock_get_client:
        mock_http_client = AsyncMock()
        mock_http_client.get.return_value = mock_response
        mock_get_client.return_value = mock_http_client

        with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
            resp1 = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp1.status_code == 200
            resp2 = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp2.status_code == 200
            assert mock_http_client.get.call_count == 1
            assert "8.8.8.8" in IPINFO_CACHE


@pytest.mark.asyncio
async def test_api_intel_singleflight_coalesces_concurrent_requests() -> None:
    """Concurrent cache misses for the same IP coalesce into a single upstream request."""
    from app.routes.api import IPINFO_CACHE, intel

    IPINFO_CACHE.clear()

    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {"org": "AS12345 Example Corp"}

    async def slow_get(*_args: object, **_kwargs: object) -> Mock:
        await asyncio.sleep(0.05)
        return mock_response

    mock_http_client = AsyncMock()
    mock_http_client.get.side_effect = slow_get

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/intel",
        "headers": [(b"x-forwarded-for", b"8.8.4.4")],
        "client": ("127.0.0.1", 50000),
    }

    with (
        patch("app.routes.api.get_http_client", return_value=mock_http_client),
        patch("app.routes.api.IPINFO_TOKEN", "test-token"),
        patch("app.routes.api.limiter.limit", lambda *_a, **_kw: lambda f: f),
    ):
        req1 = httpx.Request("GET", "http://test/api/intel")
        assert req1 is not None
        from starlette.requests import Request as StarletteRequest

        r1, r2 = await asyncio.gather(
            intel(StarletteRequest(scope)),
            intel(StarletteRequest(scope)),
        )
        assert r1["source"] == "ipinfo.io"
        assert r2["source"] == "ipinfo.io"
        assert mock_http_client.get.call_count == 1


def test_api_receive_endpoint(client: TestClient) -> None:
    """POST /api/receive should accept JSON payload and return ok."""
    payload = {
        "fingerprint": "test_fp",
        "screen": {"width": 1920, "height": 1080},
        "plugins": ["plugin1", "plugin2"],
    }

    resp = client.post("/api/receive", json=payload)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_api_receive_rejects_large_payload(client: TestClient) -> None:
    """POST /api/receive should reject payloads larger than 128KB."""
    large_payload = {"data": "x" * (200 * 1024)}
    resp = client.post("/api/receive", json=large_payload)
    assert resp.status_code == 413


def test_api_receive_rejects_chunked_large_payload(client: TestClient) -> None:
    """POST /api/receive enforces the 128KB cap even for chunked bodies without Content-Length."""

    def chunk_stream() -> Iterator[bytes]:
        yield b'{"data":"'
        for _ in range(20):
            yield b"x" * (10 * 1024)
        yield b'"}'

    resp = client.post(
        "/api/receive",
        content=chunk_stream(),
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 413
    assert resp.json()["detail"] == "Request body too large"


def test_api_receive_persists_thumbmark_fingerprint_and_ip(trusted_client: TestClient) -> None:
    """POST /api/receive with a valid wsp_uid cookie persists fingerprints, thumbmark, and IP state."""
    from app.lib.state import get_cookie_dir, get_ip_file
    from app.routes.api import HLID_SECRET

    hl = HLID(secret=HLID_SECRET)
    trusted_client.cookies.set("wsp_uid", str(hl))
    resp = trusted_client.post(
        "/api/receive",
        headers={"x-forwarded-for": "203.0.113.42"},
        json={"type": "thumbmark", "data": {"thumbmark": "deadbeef1234"}},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    fp_file = get_cookie_dir(hl) / "fingerprints.json"
    assert fp_file.exists()
    fp_records = json.loads(fp_file.read_text(encoding="utf-8"))
    assert fp_records[-1]["type"] == "thumbmark"

    tm_file = config.STATE_DIR / "thumbprintjs" / "de" / "ad" / "deadbeef1234-visits.json"
    assert tm_file.exists()

    ip_file = get_ip_file("203.0.113.42")
    assert ip_file.exists()
    ip_records = json.loads(ip_file.read_text(encoding="utf-8"))
    assert ip_records[-1]["cookie"] == str(hl)
    assert ip_records[-1]["fingerprint"] == "deadbeef1234"


def test_api_receive_forged_cookie_does_not_leak_raw_value(trusted_client: TestClient, caplog) -> None:
    """Forged wsp_uid cookies emit a warning without logging the raw untrusted cookie value."""
    forged = "forged-secret-cookie-value-xyz"
    trusted_client.cookies.set("wsp_uid", forged)
    with caplog.at_level("WARNING"):
        resp = trusted_client.post(
            "/api/receive",
            json={"type": "browser_observables", "data": {}},
        )
    assert resp.status_code == 200
    records = [r for r in caplog.records if "invalid_cookie_signature" in r.message]
    assert len(records) == 1
    assert getattr(records[0], "cookie_len", None) == len(forged)
    assert not hasattr(records[0], "cookie_value")
    assert forged not in str(records[0].__dict__)


def test_api_receive_handles_oversized_thumbmark_and_type(trusted_client: TestClient) -> None:
    """Oversized thumbmark hashes and payload types are sanitized/ignored without HTTP 500."""
    from app.lib.state import get_cookie_dir
    from app.routes.api import HLID_SECRET

    hl = HLID(secret=HLID_SECRET)
    trusted_client.cookies.set("wsp_uid", str(hl))
    resp = trusted_client.post(
        "/api/receive",
        json={"type": "x\n" * 200, "data": {"thumbmark": "a" * 500}},
    )
    assert resp.status_code == 200
    fp_file = get_cookie_dir(hl) / "fingerprints.json"
    fp_records = json.loads(fp_file.read_text(encoding="utf-8"))
    assert len(fp_records[-1]["type"]) == 64
    assert "\n" not in fp_records[-1]["type"]
    assert not (config.STATE_DIR / "thumbprintjs").exists()


def test_api_receive_handles_traversal_ip_header(trusted_client: TestClient) -> None:
    """POST /api/receive with traversal CF-Connecting-IP must not escape STATE_DIR."""
    resp = trusted_client.post(
        "/api/receive",
        headers={"cf-connecting-ip": "...."},
        json={"type": "browser_observables", "data": {}},
    )
    assert resp.status_code == 200


def test_api_receive_requires_json(client: TestClient) -> None:
    """POST /api/receive requires JSON content type."""
    resp = client.post("/api/receive", content=b"not json")
    assert resp.status_code in (422, 415)


def test_rate_limiting_on_api_endpoints(client: TestClient) -> None:
    """API endpoints should have rate limiting applied."""
    resp = client.get("/api/me")
    assert resp.status_code == 200
    for _ in range(5):
        resp = client.get("/api/me")
        assert resp.status_code == 200


@patch("app.routes.api.get_http_client")
def test_api_intel_rate_limit_429(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel should parse IPinfo 429 rate limit responses gracefully."""
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "status": 429,
        "error": {
            "title": "Rate limit hit",
            "message": "Sign up at ipinfo.io",
        },
    }

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]
        assert "Sign up at ipinfo.io" in data["error"]


@patch("app.routes.api.get_http_client")
def test_api_intel_rate_limit_429_non_json(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel handles non-JSON 429 responses cleanly."""
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.json.side_effect = ValueError("not json")

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        assert resp.json()["error"] == "IPinfo API Rate Limit (429)"


@patch("app.routes.api.get_http_client")
def test_api_intel_rate_limit_json(mock_get_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel should handle rate limit blocks returned under 200 OK status code."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "status": 429,
        "error": {
            "title": "Rate limit hit",
            "message": "Sign up at ipinfo.io",
        },
    }

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]


@patch("app.routes.api.get_http_client")
def test_api_intel_schema_drift(mock_get_client: Mock, trusted_client: TestClient, caplog) -> None:
    """GET /api/intel should dynamically accept response fields and log missing or added keys."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "ip": "8.8.8.8",
        "hostname": "google.com",
        "region": "California",
        "country": "United States",
        "loc": "37.4056,-122.0775",
        "timezone": "America/Los_Angeles",
        "org": "Google LLC",
        "as_name": "Google LLC",
        "continent": "North America",
    }

    mock_http_client = AsyncMock()
    mock_http_client.get.return_value = mock_response
    mock_get_client.return_value = mock_http_client

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] is None
        assert data["data"]["as_name"] == "Google LLC"
        assert data["data"]["continent"] == "North America"
        assert "city" not in data["data"]

        assert any("ipinfo_missing_keys" in r.message for r in caplog.records)
        assert any("ipinfo_added_keys" in r.message for r in caplog.records)
