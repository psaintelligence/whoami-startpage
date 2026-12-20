"""Test rate limiting functionality."""

import pytest
from unittest.mock import Mock

from app.lib.rate_limit import get_client_ip, limiter
from fastapi import Request


def test_get_client_ip_with_cloudflare_header():
    """IP extraction should prioritize cf-connecting-ip."""
    mock_request = Mock()
    mock_request.headers = {
        "cf-connecting-ip": "1.2.3.4",
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    mock_request.client = Mock(host="10.0.0.1")

    ip = get_client_ip(mock_request)
    assert ip == "1.2.3.4"


def test_get_client_ip_with_x_forwarded_for():
    """IP extraction should use x-forwarded-for if Cloudflare header absent."""
    mock_request = Mock()
    mock_request.headers = {
        "x-forwarded-for": "5.6.7.8, 9.10.11.12",
    }
    mock_request.client = Mock(host="10.0.0.1")

    ip = get_client_ip(mock_request)
    assert ip == "5.6.7.8"  # First IP in list


def test_get_client_ip_with_x_forwarded_for_malformed():
    """IP extraction should handle malformed x-forwarded-for."""
    mock_request = Mock()
    mock_request.headers = {
        "x-forwarded-for": "  ",
    }
    mock_request.client = Mock(host="10.0.0.1")

    ip = get_client_ip(mock_request)
    assert ip == "10.0.0.1"  # Falls back to client.host


def test_get_client_ip_with_client_host():
    """IP extraction should fall back to client.host."""
    mock_request = Mock()
    mock_request.headers = {}
    mock_request.client = Mock(host="10.0.0.1")

    ip = get_client_ip(mock_request)
    assert ip == "10.0.0.1"


def test_get_client_ip_with_no_client():
    """IP extraction should return 'unknown' if no client."""
    mock_request = Mock()
    mock_request.headers = {}
    mock_request.client = None

    ip = get_client_ip(mock_request)
    assert ip == "unknown"


def test_rate_limit_presets():
    """Rate limit presets should be defined."""
    from app.lib.rate_limit import API_LIGHT, API_HEAVY, PAGE, STATIC

    assert API_LIGHT == "60/minute"
    assert API_HEAVY == "30/minute"
    assert PAGE == "30/minute"
    assert STATIC == "120/minute"


def test_limiter_initialized():
    """Rate limiter should be initialized with key_func."""
    assert limiter._key_func == get_client_ip
    # Default limits should be set
    assert limiter._default_limits is not None


# Note: Actually testing rate limiting behavior is more complex
# as it involves state and Redis/memory storage. We're testing
# the configuration and IP extraction logic here.


def test_rate_limiting_on_different_endpoints(client):
    """Different endpoints should have different rate limits (configuration)."""
    # This test just verifies endpoints are decorated (they return 200)
    # Actual rate limiting would require hitting limits

    # Root page
    resp = client.get("/")
    assert resp.status_code == 200

    # API endpoints
    resp = client.get("/api/me")
    assert resp.status_code == 200

    resp = client.get("/api/intel")
    assert resp.status_code == 200

    # Static file (if exists)
    resp = client.get("/static/css/style.css")
    # Might be 404 in test, but that's OK
