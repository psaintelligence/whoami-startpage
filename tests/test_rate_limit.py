"""Test rate limiting and centralized client IP extraction."""

from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.lib.rate_limit import API_HEAVY, API_LIGHT, PAGE, STATIC, get_client_ip, limiter


def test_get_client_ip_with_cloudflare_header() -> None:
    """IP extraction prioritizes cf-connecting-ip from a trusted proxy."""
    mock_request = Mock()
    mock_request.headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    mock_request.client = Mock(host="10.0.0.1")

    assert get_client_ip(mock_request) == "1.2.3.4"


def test_get_client_ip_with_x_forwarded_for() -> None:
    """IP extraction picks rightmost untrusted IP from x-forwarded-for when Cloudflare header absent."""
    mock_request = Mock()
    mock_request.headers = {
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    mock_request.client = Mock(host="10.0.0.1")

    assert get_client_ip(mock_request) == "9.10.11.12"


def test_get_client_ip_ignores_untrusted_peer_headers() -> None:
    """Proxy headers from an untrusted direct peer are ignored."""
    mock_request = Mock()
    mock_request.headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8",
    }
    mock_request.client = Mock(host="198.51.100.42")

    assert get_client_ip(mock_request) == "198.51.100.42"


def test_get_client_ip_rejects_malformed_cf_header() -> None:
    """Malformed CF-Connecting-IP values fall back to valid XFF or peer IP."""
    mock_request = Mock()
    mock_request.headers = {
        "cf-connecting-ip": "../../etc/passwd",
        "x-forwarded-for": "5.6.7.8",
    }
    mock_request.client = Mock(host="10.0.0.1")

    assert get_client_ip(mock_request) == "5.6.7.8"


def test_get_client_ip_with_x_forwarded_for_malformed() -> None:
    """IP extraction falls back to client.host on malformed x-forwarded-for."""
    mock_request = Mock()
    mock_request.headers = {
        "x-forwarded-for": "  ",
    }
    mock_request.client = Mock(host="10.0.0.1")

    assert get_client_ip(mock_request) == "10.0.0.1"


def test_get_client_ip_with_client_host() -> None:
    """IP extraction falls back to client.host."""
    mock_request = Mock()
    mock_request.headers = {}
    mock_request.client = Mock(host="10.0.0.1")

    assert get_client_ip(mock_request) == "10.0.0.1"


def test_get_client_ip_with_no_client() -> None:
    """IP extraction returns 'unknown' if no client."""
    mock_request = Mock()
    mock_request.headers = {}
    mock_request.client = None

    assert get_client_ip(mock_request) == "unknown"


def test_rate_limit_presets() -> None:
    """Rate limit presets should be defined with heavier limit stricter than light."""
    assert API_LIGHT == "60/minute"
    assert API_HEAVY == "30/minute"
    assert PAGE == "30/minute"
    assert STATIC == "120/minute"


def test_limiter_initialized() -> None:
    """Rate limiter should be initialized with centralized get_client_ip."""
    assert limiter._key_func == get_client_ip
    assert limiter._default_limits is not None


def test_rate_limiting_on_different_endpoints(client: TestClient) -> None:
    """Decorated endpoints respond normally under rate limit."""
    assert client.get("/").status_code == 200
    assert client.get("/api/me").status_code == 200
    assert client.get("/api/intel").status_code == 200
    client.get("/static/css/style.css")
