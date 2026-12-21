"""Test centralized network helpers: IP parsing, trust checks, and HTTPS detection."""

from unittest.mock import Mock, patch

import pytest
from fastapi import Request

from app.lib.network import get_client_ip, is_https_request, is_public_ip, is_trusted_proxy, parse_valid_ip


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.2.3.4", "1.2.3.4"),
        ("  203.0.113.10  ", "203.0.113.10"),
        ("2001:0db8::1", "2001:db8::1"),
        ("", None),
        ("   ", None),
        (None, None),
        ("not-an-ip", None),
        ("../../etc/passwd", None),
    ],
)
def test_parse_valid_ip(raw: str | None, expected: str | None) -> None:
    assert parse_valid_ip(raw) == expected


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("8.8.8.8", True),
        ("1.1.1.1", True),
        ("2606:4700:4700::1111", True),
        ("127.0.0.1", False),
        ("::1", False),
        ("10.0.0.1", False),
        ("172.16.5.4", False),
        ("192.168.1.1", False),
        ("100.64.0.1", False),  # CGNAT
        ("169.254.1.1", False),  # link-local
        ("fc00::1", False),  # ULA
        ("fe80::1", False),  # IPv6 link-local
        ("224.0.0.1", False),  # IPv4 multicast
        ("ff02::1", False),  # IPv6 multicast
        ("not-an-ip", False),
    ],
)
def test_is_public_ip(ip: str, expected: bool) -> None:
    assert is_public_ip(ip) is expected


@pytest.mark.parametrize(
    ("peer", "expected"),
    [
        ("127.0.0.1", True),
        ("::1", True),
        ("::ffff:127.0.0.1", True),
        ("10.1.2.3", True),
        ("172.20.0.5", True),
        ("192.168.0.10", True),
        ("fd00::1", True),
        ("203.0.113.5", False),
        ("8.8.8.8", False),
        ("testclient", False),
        (None, False),
    ],
)
def test_is_trusted_proxy(peer: str | None, expected: bool) -> None:
    assert is_trusted_proxy(peer) is expected


def test_get_client_ip_prefers_cf_connecting_ip_over_xff() -> None:
    req = Mock(spec=Request)
    req.client = Mock(host="127.0.0.1")
    req.headers = {
        "cf-connecting-ip": "203.0.113.10",
        "x-forwarded-for": "198.51.100.1, 10.0.0.2",
    }
    assert get_client_ip(req) == "203.0.113.10"


@pytest.mark.parametrize(
    ("xff", "expected"),
    [
        ("5.6.7.8, 10.0.0.2", "5.6.7.8"),
        ("1.1.1.1, 203.0.113.5, 10.0.0.2", "203.0.113.5"),
        ("192.168.1.1, 10.0.0.2, 172.16.0.1", "192.168.1.1"),
        ("bad, 198.51.100.9, 127.0.0.1", "198.51.100.9"),
    ],
)
def test_get_client_ip_xff_rightmost_untrusted(xff: str, expected: str) -> None:
    req = Mock(spec=Request)
    req.client = Mock(host="127.0.0.1")
    req.headers = {"x-forwarded-for": xff}
    assert get_client_ip(req) == expected


def test_is_https_request_modes() -> None:
    req = Mock(spec=Request)
    req.url = Mock(scheme="http")
    req.client = Mock(host="203.0.113.5")
    req.headers = {}

    with patch("app.lib.network.config.COOKIE_SECURE", "true"):
        assert is_https_request(req) is True

    with patch("app.lib.network.config.COOKIE_SECURE", "false"):
        req.url.scheme = "https"
        assert is_https_request(req) is False

    with patch("app.lib.network.config.COOKIE_SECURE", "auto"):
        req.url.scheme = "https"
        assert is_https_request(req) is True

        req.url.scheme = "http"
        req.headers = {"x-forwarded-proto": "https"}
        # Untrusted peer cannot spoof X-Forwarded-Proto
        assert is_https_request(req) is False

        # Trusted peer honors X-Forwarded-Proto (first value)
        req.client = Mock(host="127.0.0.1")
        req.headers = {"x-forwarded-proto": "https, http"}
        assert is_https_request(req) is True

        req.headers = {"x-forwarded-proto": "http"}
        assert is_https_request(req) is False
