"""Test page routes and SVG icon loading."""

import pytest
from unittest.mock import patch, mock_open

from app.routes.pages import load_svg_icons, svg_cache


def test_index_page_loads(client):
    """Root page should return HTML with phase1 data."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("content-type", "")

    # Should contain expected elements in HTML
    html = resp.text
    assert "whoami-startpage" in html  # Check title contains whoami-startpage
    # Should contain SVG icons
    assert "svg" in html.lower()

    # Should have rate limiting applied (but test client won't hit limits)


def test_svg_icons_loaded():
    """SVG icon loading should glob *.svg files and add accessibility attributes."""
    # Mock Path.glob to return fake SVG files
    mock_svg_content = (
        '<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path/></svg>'
    )

    with patch("app.routes.pages.Path") as MockPath:
        mock_img_path = MockPath.return_value
        mock_svg_path = MockPath.return_value
        mock_svg_path.stem = "testicon"
        mock_svg_path.name = "testicon.svg"

        # Mock glob to return a list with our mock SVG path
        mock_img_path.glob.return_value = [mock_svg_path]
        # Mock read_text to return SVG content
        mock_svg_path.read_text.return_value = mock_svg_content

        # Clear cache before test
        svg_cache.clear()

        icons = load_svg_icons(img_path=mock_img_path)

        # Should have processed the SVG
        assert len(icons) == 1
        assert "testicon" in icons
        svg_output = icons["testicon"]
        # Should have added accessibility attributes
        assert 'width="20"' in svg_output
        assert 'height="20"' in svg_output
        assert 'title="Testicon"' in svg_output
        assert 'aria-label="Testicon"' in svg_output
        assert 'role="img"' in svg_output

        # Mock glob should have been called
        mock_img_path.glob.assert_called_with("*.svg")


def test_svg_icons_cached():
    """SVG icons should be cached using cachetools TTLCache."""
    # Clear cache first
    svg_cache.clear()
    assert svg_cache.currsize == 0

    # Create a mock for the actual loading
    with patch("app.routes.pages.Path") as MockPath:
        mock_img_path = MockPath.return_value
        mock_svg_path = MockPath.return_value
        mock_svg_path.stem = "test"
        mock_svg_path.name = "test.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.return_value = "<svg></svg>"

        # First call should load from disk
        icons1 = load_svg_icons(img_path=mock_img_path)
        assert svg_cache.currsize == 1

        # Second call should return cached result
        icons2 = load_svg_icons(img_path=mock_img_path)
        # Should be same object (cached)
        assert icons1 is icons2

        # Mock should only be called once (cached on second call)
        assert mock_img_path.glob.call_count == 1


def test_svg_icons_handles_missing_files():
    """Missing or unreadable SVG files should be handled gracefully."""
    with patch("app.routes.pages.Path") as MockPath:
        mock_img_path = MockPath.return_value
        mock_svg_path = MockPath.return_value
        mock_svg_path.stem = "badicon"
        mock_svg_path.name = "badicon.svg"
        mock_img_path.glob.return_value = [mock_svg_path]

        # Simulate file read error
        mock_svg_path.read_text.side_effect = IOError("File not found")

        # Clear cache
        svg_cache.clear()

        icons = load_svg_icons(img_path=mock_img_path)

        # Should have entry but empty string
        assert "badicon" in icons
        assert icons["badicon"] == ""


def test_svg_icons_preserves_existing_dimensions():
    """SVG icons that already have width/height should not get duplicates."""
    existing_svg = '<svg width="24" height="24" viewBox="0 0 24 24"></svg>'

    with patch("app.routes.pages.Path") as MockPath:
        mock_img_path = MockPath.return_value
        mock_svg_path = MockPath.return_value
        mock_svg_path.stem = "existing"
        mock_svg_path.name = "existing.svg"
        mock_img_path.glob.return_value = [mock_svg_path]
        mock_svg_path.read_text.return_value = existing_svg

        svg_cache.clear()
        icons = load_svg_icons(img_path=mock_img_path)

        svg_output = icons["existing"]
        # Should not add duplicate width/height
        assert svg_output.count("width=") == 1
        assert svg_output.count("height=") == 1
        # Should still add accessibility attributes
        assert 'title="Existing"' in svg_output
        assert 'aria-label="Existing"' in svg_output
        assert 'role="img"' in svg_output


def test_known_svg_titles():
    """Known platform icons should get proper titles."""
    from app.routes.pages import load_svg_icons
    from pathlib import Path

    img_path = Path(__file__).parent.parent / "app" / "static" / "img"
    if not img_path.exists():
        return

    # Clear cache so we load fresh from disk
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
            assert f'title="{title}"' in icons[name], (
                f"Icon '{name}' missing title=\"{title}\""
            )


def test_messaging_platform_icons_present():
    """All messaging and developer platform SVG files should exist on disk."""
    from pathlib import Path

    img_path = Path(__file__).parent.parent / "app" / "static" / "img"
    expected = {
        # Messaging platforms (round 1)
        "whatsapp",
        "telegram",
        "discord",
        "slack",
        "wechat",
        "zoom",
        # Developer / power-user platforms (round 2)
        "github",
        "amazon",
        "reddit",
        "dropbox",
        # Additional common platforms (round 3)
        "linkedin",
        "instagram",
        "pinterest",
        "spotify",
        "paypal",
    }
    found = {p.stem for p in img_path.glob("*.svg")}
    missing = expected - found
    assert not missing, f"Missing SVG icons: {missing}"


def test_login_detection_html_has_sixteen_skeletons(client):
    """Login detection card should render skeleton placeholders for all 16 targets."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text
    # Skeletons ls-0 through ls-15
    for i in range(16):
        assert f'id="ls-{i}"' in html, f"Missing skeleton id ls-{i}"
    assert 'id="ls-16"' not in html, "Should only have 16 login detection items"
