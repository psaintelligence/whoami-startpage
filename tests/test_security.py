"""Test security headers and streaming request body size middleware."""

from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.testclient import TestClient

from app.lib.security import SecurityHeadersMiddleware


def test_security_headers_present(client: TestClient) -> None:
    """Essential security headers should be present on HTML responses."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers.get("x-robots-tag") == "noindex, nofollow, nosnippet, noarchive"
    assert resp.headers.get("x-content-type-options") == "nosniff"

    csp = resp.headers.get("content-security-policy")
    assert csp is not None
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp


def test_security_headers_on_api_endpoints(client: TestClient) -> None:
    """Security headers should also be present on API endpoints."""
    resp = client.get("/api/me")
    assert resp.status_code == 200
    assert resp.headers.get("x-robots-tag") == "noindex, nofollow, nosnippet, noarchive"
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("content-security-policy") is not None


def test_security_headers_on_static_files(client: TestClient) -> None:
    """Static files should also have security headers."""
    resp = client.get("/static/css/style.css")
    if resp.status_code == 200:
        assert resp.headers.get("x-robots-tag") == "noindex, nofollow, nosnippet, noarchive"
        assert resp.headers.get("x-content-type-options") == "nosniff"


def test_csp_allows_external_images_for_demo(client: TestClient) -> None:
    """CSP allows external images from all login-detection domains for XS-Leak demo."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy") or ""

    for domain in (
        "https://accounts.google.com",
        "https://login.live.com",
        "https://www.bing.com",
        "https://www.facebook.com",
        "https://twitter.com",
        "https://my.telegram.org",
        "https://slack.com",
        "https://zoom.us",
        "https://github.com",
        "https://www.amazon.com",
        "https://www.reddit.com",
        "https://www.dropbox.com",
        "https://www.linkedin.com",
        "https://www.instagram.com",
        "https://www.pinterest.com",
        "https://open.spotify.com",
        "https://www.paypal.com",
    ):
        assert domain in csp

    assert "frame-ancestors 'none'" not in csp


def test_no_restrictive_headers_for_demo(client: TestClient) -> None:
    """Certain restrictive headers are intentionally omitted for demo purposes."""
    resp = client.get("/")
    assert "x-frame-options" not in resp.headers
    assert "referrer-policy" not in resp.headers
    assert "permissions-policy" not in resp.headers
    assert "cross-origin-opener-policy" not in resp.headers


def test_security_middleware_content_length_large(client: TestClient) -> None:
    """POST with content-length > 128KB returns 413 with security headers."""
    headers = {"content-length": "200000"}
    resp = client.post("/api/receive", headers=headers)
    assert resp.status_code == 413
    assert resp.json()["detail"] == "Request body too large"
    assert resp.headers.get("x-content-type-options") == "nosniff"


def test_security_middleware_chunked_body_large(client: TestClient) -> None:
    """Chunked POST exceeding 128KB without Content-Length returns 413."""

    def chunks() -> Iterator[bytes]:
        for _ in range(16):
            yield b"a" * (10 * 1024)

    resp = client.post(
        "/api/receive",
        content=chunks(),
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 413
    assert resp.json()["detail"] == "Request body too large"
    assert resp.headers.get("x-content-type-options") == "nosniff"


def test_security_middleware_content_length_invalid(client: TestClient) -> None:
    """Invalid content-length passes through to streaming check."""
    headers = {"content-length": "not-a-number"}
    resp = client.post("/api/receive", headers=headers)
    assert resp.status_code != 413


def test_security_middleware_content_length_small_passes(client: TestClient) -> None:
    """POST with small body passes."""
    resp = client.post("/api/receive", json={"test": "data"})
    assert resp.status_code == 200


def test_security_middleware_get_with_large_content_length_ignored(client: TestClient) -> None:
    """GET request with large content-length is ignored."""
    headers = {"content-length": "200000"}
    resp = client.get("/", headers=headers)
    assert resp.status_code == 200


def test_csp_no_unsafe_inline_or_eval(client: TestClient) -> None:
    """CSP should not contain unsafe-inline or unsafe-eval."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy") or ""
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp


def test_trusted_host_middleware_enforces_allowed_hosts() -> None:
    """TrustedHostMiddleware blocks disallowed Host headers when configured."""
    test_app = FastAPI()
    test_app.add_middleware(TrustedHostMiddleware, allowed_hosts=["whoami.example.com"])
    test_app.add_middleware(SecurityHeadersMiddleware)

    @test_app.get("/ping")
    async def ping() -> dict[str, bool]:
        return {"ok": True}

    with TestClient(test_app, base_url="http://whoami.example.com") as ok_client:
        assert ok_client.get("/ping").status_code == 200
        assert ok_client.get("/ping", headers={"host": "evil.example.net"}).status_code == 400
