#!/usr/bin/env python3
"""Fetch real site favicons from DuckDuckGo's icon service and save them as
SVG-wrapped files in app/static/img/.

DuckDuckGo serves favicons at:
    https://icons.duckduckgo.com/ip3/<domain>.ico

The downloaded image (usually PNG despite the .ico extension) is base64-encoded
and embedded inside an SVG <image> element so the existing load_svg_icons()
infrastructure continues to work without any template changes.

Usage:
    python3 scripts/update-favicons.py [--force]

Without --force the script skips icons that already exist on disk and are
non-trivial (>200 bytes, i.e. not a hand-crafted placeholder).
With --force it re-downloads and overwrites all icons.
"""

from __future__ import annotations

import argparse
import base64
import sys
import urllib.request
import urllib.error
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
IMG_DIR = SCRIPT_DIR.parent / "app" / "static" / "img"

# Site name → domain for DuckDuckGo icon service
SITES: dict[str, str] = {
    "google":    "google.com",
    "microsoft": "microsoft.com",
    "facebook":  "facebook.com",
    "x":         "x.com",
    "telegram":  "telegram.org",
    "slack":     "slack.com",
    "zoom":      "zoom.us",
    "github":    "github.com",
    "amazon":    "amazon.com",
    "reddit":    "reddit.com",
    "dropbox":   "dropbox.com",
    "linkedin":  "linkedin.com",
    "instagram": "instagram.com",
    "pinterest": "pinterest.com",
    "spotify":   "accounts.spotify.com",
    "paypal":    "paypal.com",
}

DDG_ICON_URL = "https://icons.duckduckgo.com/ip3/{domain}.ico"


def fetch_icon(domain: str) -> tuple[bytes, str] | None:
    """Fetch favicon from DuckDuckGo. Returns (image_bytes, mime_type) or None."""
    url = DDG_ICON_URL.format(domain=domain)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "wsp-favicon-updater/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
            content_type = resp.headers.get("Content-Type", "image/png")
            return data, content_type
    except urllib.error.HTTPError as exc:
        print(f"  ERROR: HTTP {exc.code} for {url}", file=sys.stderr)
    except Exception as exc:
        print(f"  ERROR: {exc} for {url}", file=sys.stderr)
    return None


def build_svg(image_bytes: bytes, mime_type: str) -> str:
    """Wrap image data in an SVG with an embedded base64 <image> element."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    # Normalise mime type — DuckDuckGo often serves PNG as image/x-icon
    if "png" in mime_type or image_bytes[:4] == b"\x89PNG":
        mime = "image/png"
    elif "webp" in mime_type:
        mime = "image/webp"
    else:
        mime = "image/x-icon"

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24">'
        f'<image href="data:{mime};base64,{b64}" width="24" height="24"/>'
        '</svg>'
    )


def is_real_favicon(path: Path) -> bool:
    """Check if an existing SVG file is already a fetched favicon (contains base64 image)."""
    if not path.exists():
        return False
    content = path.read_text()
    return "data:image/" in content and "<image" in content


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch site favicons from DuckDuckGo.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing fetched icons.")
    args = parser.parse_args()

    IMG_DIR.mkdir(parents=True, exist_ok=True)

    updated = 0
    skipped = 0
    failed = 0

    for site, domain in SITES.items():
        dest = IMG_DIR / f"{site}.svg"

        if dest.exists() and is_real_favicon(dest) and not args.force:
            print(f"  skip   {site:12s} ({domain}) — already fetched")
            skipped += 1
            continue

        if dest.exists() and not args.force and not is_real_favicon(dest):
            print(f"  skip   {site:12s} ({domain}) — keeping hand-crafted icon (use --force to overwrite)")
            skipped += 1
            continue

        print(f"  fetch  {site:12s} ({domain}) ...")
        result = fetch_icon(domain)
        if result is None:
            failed += 1
            continue

        image_bytes, content_type = result
        if len(image_bytes) < 100:
            print(f"  WARN   {site:12s} — response too small ({len(image_bytes)} bytes), skipping")
            failed += 1
            continue

        svg = build_svg(image_bytes, content_type)
        dest.write_text(svg, encoding="utf-8")
        print(f"  ok     {site:12s} → {dest.name} ({len(image_bytes)} bytes)")
        updated += 1

    print()
    print(f"Updated: {updated}  Skipped: {skipped}  Failed: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
