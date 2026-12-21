"""Test routes/__init__.py extract_phase1 function."""

from unittest.mock import Mock, patch

from fastapi import Request

from app.routes import extract_phase1


def test_extract_phase1_with_cf_headers() -> None:
    """extract_phase1 prioritizes cf-connecting-ip when direct peer is a trusted proxy."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
        "cf-ja3-hash": "abc123",
        "cf-ja4": "t13d",
        "user-agent": "TestAgent",
        "accept-language": "en-US",
        "sec-fetch-site": "none",
        "cf-ray": "ray123",
        "cf-ipcountry": "US",
    }
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ip"] == "1.2.3.4"
    assert result["ja3_hash"] == "abc123"
    assert result["ja4"] == "t13d"
    assert result["user_agent"] == "TestAgent"
    assert result["accept_language"] == "en-US"
    assert result["accept"] is None
    assert result["accept_encoding"] is None
    assert result["referer"] is None
    assert result["http_version"] == "1.1"
    assert result["sec_fetch_site"] == "none"
    assert result["cf_ray"] == "ray123"
    assert result["cf_ipcountry"] == "US"
    assert isinstance(result["geoip"], dict)


def test_extract_phase1_with_x_forwarded_for() -> None:
    """extract_phase1 picks rightmost untrusted IP from x-forwarded-for if cf-connecting-ip missing."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ip"] == "9.10.11.12"
    assert result["ja3_hash"] is None
    assert result["cf_ipcountry"] is None


def test_extract_phase1_ignores_headers_from_untrusted_peer() -> None:
    """extract_phase1 ignores proxy headers from untrusted public peers."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8",
    }
    mock_request.client = Mock(host="203.0.113.9")

    result = extract_phase1(mock_request)
    assert result["ip"] == "203.0.113.9"


def test_extract_phase1_with_client_host() -> None:
    """extract_phase1 falls back to client.host."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {}
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ip"] == "10.0.0.1"


def test_extract_phase1_no_client() -> None:
    """extract_phase1 returns 'unknown' if no client."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {}
    mock_request.client = None

    result = extract_phase1(mock_request)
    assert result["ip"] == "unknown"


def test_extract_phase1_x_forwarded_for_empty() -> None:
    """extract_phase1 handles empty x-forwarded-for."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {"x-forwarded-for": "   "}
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ip"] == "10.0.0.1"


def test_extract_phase1_x_forwarded_for_multiple_commas() -> None:
    """extract_phase1 takes first IP from x-forwarded-for list."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {"x-forwarded-for": "192.168.1.1, 10.0.0.2, 172.16.0.1"}
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ip"] == "192.168.1.1"


def test_extract_phase1_optional_headers_missing() -> None:
    """Optional headers are None if missing."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {}
    mock_request.client = Mock(host="10.0.0.1")

    result = extract_phase1(mock_request)
    assert result["ja3_hash"] is None
    assert result["ja4"] is None
    assert result["user_agent"] is None
    assert result["accept_language"] is None
    assert result["accept"] is None
    assert result["accept_encoding"] is None
    assert result["referer"] is None
    assert result["sec_fetch_site"] is None
    assert result["sec_fetch_mode"] is None
    assert result["sec_fetch_dest"] is None
    assert result["sec_fetch_user"] is None
    assert result["cf_ray"] is None
    assert result["cf_ipcountry"] is None
    assert result["http_version"] == "1.1"


def test_extract_phase1_geoip_called_with_ip() -> None:
    """extract_phase1 passes IP to geoip.lookup."""
    mock_request = Mock(spec=Request)
    mock_request.scope = {"http_version": "1.1"}
    mock_request.headers = {"cf-connecting-ip": "8.8.8.8"}
    mock_request.client = Mock(host="10.0.0.1")

    with patch("app.routes.geoip.lookup") as mock_geoip:
        result = extract_phase1(mock_request)
        mock_geoip.assert_called_once_with("8.8.8.8")
        assert result["geoip"] == mock_geoip.return_value
