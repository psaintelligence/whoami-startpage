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
    """CSP allows external images only from the 7 active XS-Leak exposure probe origins."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy") or ""

    for domain in (
        "https://login.live.com",
        "https://www.bing.com",
        "https://www.amazon.com",
        "https://www.reddit.com",
        "https://www.redditstatic.com",
        "https://www.instagram.com",
        "https://www.pinterest.com",
        "https://*.pinterest.com",
        "https://open.spotify.com",
        "https://accounts.spotify.com",
        "https://my.telegram.org",
    ):
        assert domain in csp

    for pruned in (
        "https://accounts.google.com",
        "https://www.facebook.com",
        "https://twitter.com",
        "https://x.com",
        "https://slack.com",
        "https://www.linkedin.com",
        "https://www.paypal.com",
        "https://github.com",
        "https://zoom.us",
        "https://www.dropbox.com",
    ):
        assert pruned not in csp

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
    """CSP should not contain unsafe-inline or unsafe-eval and should block objects."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy") or ""
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp
    assert "object-src 'none'" in csp


def test_security_middleware_duplicate_content_length_rejected() -> None:
    """Duplicate Content-Length headers are all validated against MAX_BODY_SIZE."""
    import asyncio

    test_app = FastAPI()

    @test_app.post("/echo")
    async def echo() -> dict[str, bool]:
        return {"ok": True}

    mw = SecurityHeadersMiddleware(test_app)
    sent: list[dict[str, object]] = []

    async def fake_receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"{}", "more_body": False}

    async def fake_send(msg: dict[str, object]) -> None:
        sent.append(msg)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/echo",
        "headers": [(b"content-length", b"2"), (b"content-length", b"200000")],
    }
    asyncio.run(mw(scope, fake_receive, fake_send))  # type: ignore[arg-type]
    assert sent[0]["status"] == 413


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
