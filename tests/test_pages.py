"""Test page routes, cookies, favicon revalidation, and SVG icon loading."""

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.routes.pages import FAVICON_ETAG, load_svg_icons, svg_cache


def test_index_page_loads(client: TestClient) -> None:
    """Root page should return HTML with phase1 data and HttpOnly cookie."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")

    html = resp.text
    assert "whoami-startpage" in html
    assert "svg" in html.lower()

    set_cookie = resp.headers.get("set-cookie", "")
    assert "wsp_uid=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
    # Plain HTTP without trusted HTTPS forwarding should not mark Secure
    assert "; Secure" not in set_cookie


def test_index_cookie_secure_behind_trusted_https_proxy(trusted_client: TestClient) -> None:
    """wsp_uid cookie sets Secure when X-Forwarded-Proto: https comes from a trusted proxy."""
    resp = trusted_client.get("/", headers={"x-forwarded-proto": "https"})
    assert resp.status_code == 200
    set_cookie = resp.headers.get("set-cookie", "")
    assert "wsp_uid=" in set_cookie
    assert "Secure" in set_cookie


def test_index_cookie_ignores_untrusted_forwarded_proto() -> None:
    """X-Forwarded-Proto: https from an untrusted peer does not spoof HTTPS detection."""
    with TestClient(app, client=("203.0.113.5", 50000)) as untrusted:
        resp = untrusted.get("/", headers={"x-forwarded-proto": "https"})
        assert resp.status_code == 200
        set_cookie = resp.headers.get("set-cookie", "")
        assert "; Secure" not in set_cookie


def test_favicon_etag_revalidation(client: TestClient) -> None:
    """GET /favicon.ico returns 200 initially and 304 with X-Favicon-Revalidated on matching ETag."""
    resp_fresh = client.get("/favicon.ico")
    assert resp_fresh.status_code == 200
    assert resp_fresh.headers.get("etag") == FAVICON_ETAG
    assert resp_fresh.headers.get("x-favicon-revalidated") == "false"

    resp_cached = client.get("/favicon.ico", headers={"if-none-match": FAVICON_ETAG})
    assert resp_cached.status_code == 304
    assert resp_cached.headers.get("etag") == FAVICON_ETAG
    assert resp_cached.headers.get("x-favicon-revalidated") == "true"


def test_svg_icons_loaded() -> None:
    """SVG icon loading should glob *.svg files and add accessibility attributes."""
    mock_svg_content = '<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path/></svg>'

    with patch("app.routes.pages.Path") as mock_path:
        mock_img_path = mock_path.return_value
        mock_svg_path = mock_path.return_value
        mock_svg_path.stem = "testicon"
        mock_svg_path.name = "testicon.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.return_value = mock_svg_content

        svg_cache.clear()
        icons = load_svg_icons(img_path=mock_img_path)

        assert len(icons) == 1
        assert "testicon" in icons
        svg_output = icons["testicon"]
        assert 'width="20"' in svg_output
        assert 'height="20"' in svg_output
        assert 'title="Testicon"' in svg_output
        assert 'aria-label="Testicon"' in svg_output
        assert 'role="img"' in svg_output
        mock_img_path.glob.assert_called_with("*.svg")


def test_svg_icons_handles_bare_svg_tag(tmp_path: Path) -> None:
    """<svg> tags without existing attributes should still receive accessibility attributes."""
    (tmp_path / "bare.svg").write_text("<svg><path/></svg>", encoding="utf-8")

    svg_cache.clear()
    icons = load_svg_icons(img_path=tmp_path)
    svg_output = icons["bare"]

    assert svg_output.startswith("<svg ")
    assert 'width="20"' in svg_output
    assert 'height="20"' in svg_output
    assert 'title="Bare"' in svg_output
    assert 'aria-label="Bare"' in svg_output
    assert 'role="img"' in svg_output
    assert svg_output.endswith("><path/></svg>")


def test_svg_icons_cached() -> None:
    """SVG icons should be cached using cachetools TTLCache."""
    svg_cache.clear()
    assert svg_cache.currsize == 0

    with patch("app.routes.pages.Path") as mock_path:
        mock_img_path = mock_path.return_value
        mock_svg_path = mock_path.return_value
        mock_svg_path.stem = "test"
        mock_svg_path.name = "test.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.return_value = "<svg></svg>"

        icons1 = load_svg_icons(img_path=mock_img_path)
        assert svg_cache.currsize == 1

        icons2 = load_svg_icons(img_path=mock_img_path)
        assert icons1 is icons2
        assert mock_img_path.glob.call_count == 1


def test_svg_icons_handles_missing_files() -> None:
    """Missing or unreadable SVG files should be handled gracefully."""
    with patch("app.routes.pages.Path") as mock_path:
        mock_img_path = mock_path.return_value
        mock_svg_path = mock_path.return_value
        mock_svg_path.stem = "badicon"
        mock_svg_path.name = "badicon.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.side_effect = OSError("File not found")

        svg_cache.clear()
        icons = load_svg_icons(img_path=mock_img_path)

        assert "badicon" in icons
        assert icons["badicon"] == ""


def test_svg_icons_preserves_existing_dimensions() -> None:
    """SVG icons that already have width/height should not get duplicates."""
    existing_svg = '<svg width="24" height="24" viewBox="0 0 24 24"></svg>'

    with patch("app.routes.pages.Path") as mock_path:
        mock_img_path = mock_path.return_value
        mock_svg_path = mock_path.return_value
        mock_svg_path.stem = "existing"
        mock_svg_path.name = "existing.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.return_value = existing_svg

        svg_cache.clear()
        icons = load_svg_icons(img_path=mock_img_path)

        svg_output = icons["existing"]
        assert svg_output.count("width=") == 1
        assert svg_output.count("height=") == 1
        assert 'title="Existing"' in svg_output
        assert 'aria-label="Existing"' in svg_output
        assert 'role="img"' in svg_output


def test_known_svg_titles() -> None:
    """Known platform icons should get proper titles."""
    img_path = Path(__file__).parent.parent / "app" / "static" / "img"
    if not img_path.exists():
        return

    svg_cache.clear()
    icons = load_svg_icons(img_path=img_path)

    expected_titles = {
        "google": "Google",
        "microsoft": "Microsoft",
        "facebook": "Facebook",
        "x": "Twitter/X",
        "whatsapp": "WhatsApp",
        "telegram": "Telegram",
        "discord": "Discord",
        "slack": "Slack",
        "wechat": "WeChat",
        "zoom": "Zoom",
        "github": "GitHub",
        "amazon": "Amazon",
        "reddit": "Reddit",
        "dropbox": "Dropbox",
    }
    for name, title in expected_titles.items():
        if name in icons:
            assert f'title="{title}"' in icons[name], f"Icon '{name}' missing title=\"{title}\""


def test_messaging_platform_icons_present() -> None:
    """All messaging and developer platform SVG files should exist on disk."""
    img_path = Path(__file__).parent.parent / "app" / "static" / "img"
    expected = {
        "whatsapp",
        "telegram",
        "discord",
        "slack",
        "wechat",
        "zoom",
        "github",
        "amazon",
        "reddit",
        "dropbox",
        "linkedin",
        "instagram",
        "pinterest",
        "spotify",
        "paypal",
    }
    found = {p.stem for p in img_path.glob("*.svg")}
    missing = expected - found
    assert not missing, f"Missing SVG icons: {missing}"


def test_login_detection_html_has_sixteen_skeletons(client: TestClient) -> None:
    """Login detection card should render skeleton placeholders for all 16 targets."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text
    for i in range(16):
        assert f'id="ls-{i}"' in html, f"Missing skeleton id ls-{i}"
    assert 'id="ls-16"' not in html, "Should only have 16 login detection items"
