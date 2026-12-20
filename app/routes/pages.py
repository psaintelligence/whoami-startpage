from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from pathlib import Path
import re
import cachetools

from app.lib.logger import get_logger
from app.routes import extract_phase1
from app.lib.rate_limit import limiter, PAGE
from app.lib.config import HLID_SECRET
from hlid import HLID
from app.lib.state import add_visit, add_ip_visit


FAVICON_PATH = Path(__file__).parent.parent / "static" / "img" / "favicon.svg"
FAVICON_ETAG = '"wsp-favicon-v1"'


# Cache for SVG icons (maxsize=1, TTL 24 hours)
SVG_CACHE_MAX_SIZE = 1
SVG_CACHE_TTL_SECONDS = 86400  # 24 hours
svg_cache = cachetools.TTLCache(maxsize=SVG_CACHE_MAX_SIZE, ttl=SVG_CACHE_TTL_SECONDS)


logger = get_logger()
router = APIRouter()

BASE_DIR = Path(__file__).parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@cachetools.cached(svg_cache)
def load_svg_icons(img_path=BASE_DIR / "static/img") -> dict[str, str]:
    """Load SVG icon files and return them as strings with accessibility attributes."""
    icons = {}
    # Known titles for specific platform icons
    known_titles = {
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
        "linkedin": "LinkedIn",
        "instagram": "Instagram",
        "pinterest": "Pinterest",
        "spotify": "Spotify",
        "paypal": "PayPal",
    }

    for svg_path in img_path.glob("*.svg"):
        name = svg_path.stem  # "google", "microsoft", etc.
        title = known_titles.get(name, name.capitalize())
        try:
            content = svg_path.read_text(encoding="utf-8").strip()
            # Add accessibility attributes to SVG element
            # Add width/height only if not already present
            has_width = "width=" in content
            has_height = "height=" in content
            has_title = "title=" in content
            has_aria_label = "aria-label=" in content
            has_role = "role=" in content

            # Build attributes to insert after <svg
            attrs_to_add = []
            if not has_width:
                attrs_to_add.append('width="20"')
            if not has_height:
                attrs_to_add.append('height="20"')
            if not has_title:
                attrs_to_add.append(f'title="{title}"')
            if not has_aria_label:
                attrs_to_add.append(f'aria-label="{title}"')
            if not has_role:
                attrs_to_add.append('role="img"')

            if attrs_to_add:
                # Insert attributes after <svg, before existing attributes
                # Match <svg followed by optional whitespace and optional existing attributes
                # We'll insert our attributes after <svg with a space
                content = re.sub(
                    r"<svg(\s+)",
                    f"<svg\\1{' '.join(attrs_to_add)} ",
                    content,
                    count=1,  # Only replace first occurrence (the opening tag)
                )
            icons[name] = content
        except Exception as e:
            logger.warning(f"Failed to load SVG icon {svg_path.name}: {e}")
            icons[name] = ""
    return icons


# Load icons once at module import
SVG_ICONS = load_svg_icons()


@router.get("/favicon.ico")
async def favicon(request: Request):
    """Serve favicon with a stable ETag so the browser revalidates on return visits.

    First visit  → no If-None-Match → 200 (full body).
    Return visit → If-None-Match matches → 304 (cached, no body).
    The client-side JS uses this to detect returning visitors without cookies.
    """
    if request.headers.get("if-none-match") == FAVICON_ETAG:
        return Response(status_code=304, headers={
            "ETag": FAVICON_ETAG,
            "Cache-Control": "public, max-age=31536000",
        })
    content = FAVICON_PATH.read_bytes()
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={
            "ETag": FAVICON_ETAG,
            "Cache-Control": "public, max-age=31536000",
        },
    )


@router.get("/", response_class=HTMLResponse)
@limiter.limit(PAGE)
async def index(request: Request):
    phase1 = extract_phase1(request)
    logger.info(
        "page_load",
        extra={
            "client_ip": phase1["ip"],
            "ja3_hash": phase1["ja3_hash"],
            "ja4": phase1["ja4"],
        },
    )

    cookie_val = request.cookies.get("wsp_uid")
    hl = None
    if cookie_val:
        try:
            hl = HLID(value=cookie_val, secret=HLID_SECRET)
        except ValueError:
            pass

    if hl is None:
        hl = HLID(secret=HLID_SECRET)

    # Record the visit in state
    await add_visit(hl)
    await add_ip_visit(phase1["ip"], cookie=str(hl), fingerprint=None)

    response = templates.TemplateResponse(
        request,
        "index.html",
        {"phase1": phase1, "svg_icons": SVG_ICONS, "na": "—"},
    )
    # Set signed cookie with 2 years max_age
    COOKIE_MAX_AGE_SECONDS = 31536000 * 2  # 2 years
    response.set_cookie(
        key="wsp_uid",
        value=str(hl),
        max_age=COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        samesite="Lax"
    )
    return response
