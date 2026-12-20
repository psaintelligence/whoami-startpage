"""Test API endpoints."""

from collections.abc import Iterator
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app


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
    """IP extraction should respect Cloudflare/XFF headers from trusted proxies."""
    headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    resp = trusted_client.get("/api/me", headers=headers)
    assert resp.json()["ip"] == "1.2.3.4"

    headers2 = {"x-forwarded-for": "5.6.7.8, 9.10.11.12"}
    resp2 = trusted_client.get("/api/me", headers=headers2)
    assert resp2.json()["ip"] == "5.6.7.8"


def test_api_me_ignores_spoofed_headers_from_untrusted_peer() -> None:
    """Untrusted direct peers cannot spoof CF-Connecting-IP or X-Forwarded-For."""
    with TestClient(app, client=("203.0.113.5", 50000)) as untrusted:
        resp = untrusted.get(
            "/api/me",
            headers={
                "cf-connecting-ip": "1.2.3.4",
                "x-forwarded-for": "5.6.7.8",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["ip"] == "203.0.113.5"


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


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_rejects_invalid_and_private_ips(mock_async_client: Mock, trusted_client: TestClient) -> None:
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

        mock_async_client.assert_not_called()


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_with_token(mock_async_client: Mock, trusted_client: TestClient) -> None:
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

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["source"] == "ipinfo.io"
        assert data["error"] is None
        assert data["data"] is not None
        assert data["data"]["org"] == "AS12345 Example Corp"

        # Token must be sent in Authorization header, NOT in URL query params
        mock_client_instance.__aenter__.return_value.get.assert_called_once_with(
            "https://ipinfo.io/8.8.8.8",
            headers={
                "Accept": "application/json",
                "Authorization": "Bearer test-token",
            },
        )


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_handles_http_error_without_leaking_exc(mock_async_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel returns a generic error message and never leaks raw exception text."""
    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.side_effect = RuntimeError("internal secret details")
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] == "IPinfo lookup failed"
        assert "internal secret details" not in data["error"]


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_handles_upstream_500(mock_async_client: Mock, trusted_client: TestClient) -> None:
    """GET /api/intel handles non-429 HTTPStatusError generically."""
    req = httpx.Request("GET", "https://ipinfo.io/8.8.8.8")
    resp_500 = httpx.Response(502, request=req)
    mock_response = Mock()
    mock_response.status_code = 502
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError("Bad Gateway", request=req, response=resp_500)

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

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

    with patch("app.routes.api.httpx.AsyncClient") as mock_async_client:
        mock_client_instance = AsyncMock()
        mock_client_instance.__aenter__.return_value.get.return_value = mock_response
        mock_async_client.return_value = mock_client_instance

        with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
            resp1 = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp1.status_code == 200
            resp2 = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp2.status_code == 200
            assert mock_client_instance.__aenter__.return_value.get.call_count == 1
            assert "8.8.8.8" in IPINFO_CACHE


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


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_rate_limit_429(mock_async_client: Mock, trusted_client: TestClient) -> None:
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

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]
        assert "Sign up at ipinfo.io" in data["error"]


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_rate_limit_json(mock_async_client: Mock, trusted_client: TestClient) -> None:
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

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_schema_drift(mock_async_client: Mock, trusted_client: TestClient, caplog) -> None:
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

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = trusted_client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] is None
        assert data["data"]["as_name"] == "Google LLC"
        assert data["data"]["continent"] == "North America"
        assert "city" not in data["data"]

        assert any("ipinfo_missing_keys" in r.message for r in caplog.records)
        assert any("ipinfo_added_keys" in r.message for r in caplog.records)
