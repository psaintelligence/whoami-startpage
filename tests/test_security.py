"""Test security headers middleware."""

import re


def test_security_headers_present(client):
    """Check that essential security headers are present on all responses."""
    resp = client.get("/")
    assert resp.status_code == 200

    # X-Robots-Tag should be present (discourage indexing)
    assert resp.headers.get("x-robots-tag") == "noindex, nofollow, nosnippet, noarchive"

    # X-Content-Type-Options should be present
    assert resp.headers.get("x-content-type-options") == "nosniff"

    # Content-Security-Policy should be present
    csp = resp.headers.get("content-security-policy")
    assert csp is not None
    # Should contain basic directives
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp


def test_security_headers_on_api_endpoints(client):
    """Security headers should also be present on API endpoints."""
    resp = client.get("/api/me")
    assert resp.status_code == 200

    # X-Robots-Tag present
    assert resp.headers.get("x-robots-tag") == "noindex, nofollow, nosnippet, noarchive"
    # X-Content-Type-Options present
    assert resp.headers.get("x-content-type-options") == "nosniff"

    # API endpoints also have CSP
    csp = resp.headers.get("content-security-policy")
    assert csp is not None


def test_security_headers_on_static_files(client):
    """Static files should also have security headers."""
    # Test a known static file (CSS)
    resp = client.get("/static/css/style.css")
    # Static files might be 404 if not present in test environment, but if present they should have headers
    if resp.status_code == 200:
        assert (
            resp.headers.get("x-robots-tag")
            == "noindex, nofollow, nosnippet, noarchive"
        )
        assert resp.headers.get("x-content-type-options") == "nosniff"


def test_csp_allows_external_images_for_demo(client):
    """CSP should allow external images from all login-detection domains for XS‑Leak demonstration."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy")

    # Check domains for login detection (bare domains, not wildcards)
    assert "https://accounts.google.com" in csp
    assert "https://login.live.com" in csp
    assert "https://www.bing.com" in csp
    assert "https://www.facebook.com" in csp
    assert "https://twitter.com" in csp
    assert "https://my.telegram.org" in csp
    assert "https://slack.com" in csp
    assert "https://zoom.us" in csp
    assert "https://github.com" in csp
    assert "https://www.amazon.com" in csp
    assert "https://www.reddit.com" in csp
    assert "https://www.dropbox.com" in csp
    assert "https://www.linkedin.com" in csp
    assert "https://www.instagram.com" in csp
    assert "https://www.pinterest.com" in csp
    assert "https://open.spotify.com" in csp
    assert "https://www.paypal.com" in csp

    # Should NOT contain restrictive frame-ancestors (to allow clickjacking demo)
    assert "frame-ancestors 'none'" not in csp

    # Should NOT contain restrictive referrer-policy (to allow referrer leakage demo)
    # (Note: referrer-policy is commented out in security.py, so should not appear)


def test_no_restrictive_headers_for_demo(client):
    """Certain restrictive headers should be omitted to allow demonstration."""
    resp = client.get("/")

    # X-Frame-Options should NOT be present (allows clickjacking demo)
    assert "x-frame-options" not in resp.headers

    # Referrer-Policy should NOT be present (allows referrer leakage demo)
    assert "referrer-policy" not in resp.headers

    # Permissions-Policy should NOT be present (allows fingerprinting demo)
    assert "permissions-policy" not in resp.headers

    # Cross-Origin-Opener-Policy should NOT be present (allows cross-origin communication demo)
    assert "cross-origin-opener-policy" not in resp.headers


def test_security_middleware_content_length_large(client):
    """POST with content-length > 128KB returns 413."""
    headers = {"content-length": "200000"}  # 200KB > 128KB limit
    resp = client.post("/api/receive", headers=headers)
    assert resp.status_code == 413
    assert resp.json()["detail"] == "Request body too large"


def test_security_middleware_content_length_invalid(client):
    """Invalid content-length passes through."""
    headers = {"content-length": "not-a-number"}
    resp = client.post("/api/receive", headers=headers)
    # Should not reject; endpoint may fail validation but middleware passes
    # Expect 422 or 200 depending on payload
    assert resp.status_code != 413


def test_security_middleware_content_length_small_passes(client):
    """POST with small content-length passes."""
    headers = {"content-length": "1000"}
    resp = client.post("/api/receive", headers=headers, json={"test": "data"})
    # Should not be blocked; may succeed or fail due to validation
    assert resp.status_code != 413


def test_security_middleware_get_with_large_content_length_ignored(client):
    """GET request with large content-length is ignored (method not POST/PUT/PATCH)."""
    headers = {"content-length": "200000"}
    resp = client.get("/", headers=headers)
    # Should not be blocked, returns 200
    assert resp.status_code == 200


def test_csp_no_unsafe_inline_or_eval(client):
    """CSP should not contain unsafe-inline or unsafe-eval."""
    resp = client.get("/")
    csp = resp.headers.get("content-security-policy")
    assert "unsafe-inline" not in csp
    assert "unsafe-eval" not in csp
