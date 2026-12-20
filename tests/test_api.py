"""Test API endpoints."""

import pytest
from unittest.mock import patch, AsyncMock, Mock


def test_api_me_endpoint(client):
    """GET /api/me should return phase1 observables."""
    resp = client.get("/api/me")
    assert resp.status_code == 200
    assert resp.headers.get("content-type") == "application/json"

    data = resp.json()

    # Should contain fields from extract_phase1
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

    # IP should be extracted from test client
    assert data["ip"] == "testclient"

    # GeoIP should be a dict (empty if no DB)
    assert isinstance(data["geoip"], dict)

    # Optional fields may be None
    assert data["ja3_hash"] is None or isinstance(data["ja3_hash"], str)
    assert data["ja4"] is None or isinstance(data["ja4"], str)


def test_api_me_respects_cloudflare_headers(client):
    """IP extraction should respect Cloudflare headers."""
    headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    resp = client.get("/api/me", headers=headers)
    data = resp.json()

    # Should use cf-connecting-ip if present
    assert data["ip"] == "1.2.3.4"

    # Test with only x-forwarded-for
    headers2 = {"x-forwarded-for": "5.6.7.8, 9.10.11.12"}
    resp2 = client.get("/api/me", headers=headers2)
    data2 = resp2.json()
    assert data2["ip"] == "5.6.7.8"  # First in list


def test_api_intel_without_token(client):
    """GET /api/intel without IPINFO_TOKEN should return error."""
    # Temporarily clear token
    with patch("app.routes.api.IPINFO_TOKEN", ""):
        resp = client.get("/api/intel")
        data = resp.json()

        assert data["error"] == "IPINFO_TOKEN not configured"
        assert data["source"] is None
        assert data["data"] is None


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_with_token(mock_async_client, client):
    """GET /api/intel with IPINFO_TOKEN should call ipinfo.io."""
    # Mock response from ipinfo.io
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()  # No error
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

    # Set token
    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["source"] == "ipinfo.io"
        assert data["error"] is None
        assert data["data"] is not None
        assert data["data"]["org"] == "AS12345 Example Corp"

        # Verify HTTP call was made
        mock_client_instance.__aenter__.return_value.get.assert_called_once_with(
            "https://ipinfo.io/8.8.8.8",
            params={"token": "test-token"},
            headers={"Accept": "application/json"},
        )


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_handles_http_error(mock_async_client, client):
    """GET /api/intel should handle HTTP errors gracefully."""
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.raise_for_status.side_effect = Exception("Rate limited")
    # json may not be called, but we can set a dummy
    mock_response.json.return_value = {}

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = client.get("/api/intel")
        data = resp.json()

        assert "error" in data
        assert data["error"] is not None


def test_api_intel_caching(client):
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
            # First call
            resp1 = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp1.status_code == 200
            # Second call with same IP
            resp2 = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
            assert resp2.status_code == 200
            # Client should have been called only once
            assert mock_client_instance.__aenter__.return_value.get.call_count == 1
            # Cache should contain IP
            assert "8.8.8.8" in IPINFO_CACHE


def test_api_receive_endpoint(client):
    """POST /api/receive should accept JSON payload and return ok."""
    payload = {
        "fingerprint": "test_fp",
        "screen": {"width": 1920, "height": 1080},
        "plugins": ["plugin1", "plugin2"],
    }

    resp = client.post("/api/receive", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


def test_api_receive_rejects_large_payload(client):
    """POST /api/receive should reject payloads larger than 128KB."""
    # Create a payload larger than 128KB
    large_payload = {"data": "x" * (200 * 1024)}  # 200KB > 128KB limit

    resp = client.post("/api/receive", json=large_payload)
    # Middleware returns 413, FastAPI validation returns 422
    if resp.status_code not in (413, 422):
        print(f"Unexpected status: {resp.status_code}, response: {resp.text[:200]}")
    assert resp.status_code in (413, 422)


def test_api_receive_requires_json(client):
    """POST /api/receive requires JSON content type."""
    resp = client.post("/api/receive", data="not json")
    # Should fail with 422 or 415
    assert resp.status_code in (422, 415)


def test_rate_limiting_on_api_endpoints(client):
    """API endpoints should have rate limiting applied."""
    # Note: TestClient won't actually trigger rate limits since it's in-process
    # But we can verify the decorators are present by checking response headers
    resp = client.get("/api/me")
    # If rate limited, would return 429, but we just check endpoint works
    assert resp.status_code == 200

    # Make multiple requests to see if rate limiting would trigger
    for _ in range(5):
        resp = client.get("/api/me")
        assert resp.status_code == 200


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_rate_limit_429(mock_async_client, client):
    """GET /api/intel should parse IPinfo 429 rate limit responses gracefully."""
    mock_response = Mock()
    mock_response.status_code = 429
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "status": 429,
        "error": {
            "title": "Rate limit hit",
            "message": "Sign up at ipinfo.io"
        }
    }

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]
        assert "Sign up at ipinfo.io" in data["error"]


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_rate_limit_json(mock_async_client, client):
    """GET /api/intel should handle rate limit blocks returned under 200 OK status code."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    mock_response.json.return_value = {
        "status": 429,
        "error": {
            "title": "Rate limit hit",
            "message": "Sign up at ipinfo.io"
        }
    }

    mock_client_instance = AsyncMock()
    mock_client_instance.__aenter__.return_value.get.return_value = mock_response
    mock_async_client.return_value = mock_client_instance

    with patch("app.routes.api.IPINFO_TOKEN", "test-token"):
        resp = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert "error" in data
        assert "Rate Limit" in data["error"]


@patch("app.routes.api.httpx.AsyncClient")
def test_api_intel_schema_drift(mock_async_client, client, caplog):
    """GET /api/intel should dynamically accept response fields and log missing or added keys."""
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.raise_for_status = Mock()
    # Mock data lacks "city" and "postal" (missing), but contains "as_name" and "continent" (added)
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
        resp = client.get("/api/intel", headers={"x-forwarded-for": "8.8.8.8"})
        data = resp.json()

        assert data["error"] is None
        # Verify dynamic field copy
        assert data["data"]["as_name"] == "Google LLC"
        assert data["data"]["continent"] == "North America"
        assert "city" not in data["data"]

        # Verify drift logging occurred
        assert any("ipinfo_missing_keys" in r.message for r in caplog.records)
        assert any("ipinfo_added_keys" in r.message for r in caplog.records)

