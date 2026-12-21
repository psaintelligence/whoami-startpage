import contextlib
import functools
import re
from pathlib import Path

import cachetools
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from hlid import HLID

from app import __version__
from app.lib.config import HLID_SECRET
from app.lib.logger import get_logger
from app.lib.network import etag_matches, is_https_request
from app.lib.rate_limit import PAGE, limiter
from app.lib.state import add_ip_visit, add_visit
from app.lib.xsleak_targets import XSLEAK_TARGETS, client_xsleak_targets, known_svg_titles
from app.routes import extract_phase1

FAVICON_PATH = Path(__file__).parent.parent / "static" / "img" / "favicon.svg"
FAVICON_ETAG = '"wsp-favicon-v1"'
COOKIE_MAX_AGE_SECONDS = 31536000 * 2  # 2 years

# Cache for SVG icons (maxsize=1, TTL 24 hours)
SVG_CACHE_MAX_SIZE = 1
SVG_CACHE_TTL_SECONDS = 86400  # 24 hours
svg_cache: cachetools.TTLCache[tuple[Path], dict[str, str]] = cachetools.TTLCache(
    maxsize=SVG_CACHE_MAX_SIZE, ttl=SVG_CACHE_TTL_SECONDS
)

logger = get_logger()
router = APIRouter()

BASE_DIR = Path(__file__).parent.parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@cachetools.cached(svg_cache)
def load_svg_icons(img_path: Path = BASE_DIR / "static/img") -> dict[str, str]:
    """Load SVG icon files and return them as strings with accessibility attributes."""
    icons: dict[str, str] = {}
    known_titles = known_svg_titles()

    for svg_path in img_path.glob("*.svg"):
        name = svg_path.stem
        title = known_titles.get(name, name.capitalize())
        try:
            content = svg_path.read_text(encoding="utf-8").strip()
            has_width = "width=" in content
            has_height = "height=" in content
            has_title = "title=" in content
            has_aria_label = "aria-label=" in content
            has_role = "role=" in content

            attrs_to_add: list[str] = []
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
                content = re.sub(
                    r"<svg\b",
                    f"<svg {' '.join(attrs_to_add)}",
                    content,
                    count=1,
                )
            icons[name] = content
        except Exception as e:
            logger.warning(f"Failed to load SVG icon {svg_path.name}: {e}")
            icons[name] = ""
    return icons


@functools.lru_cache(maxsize=1)
def _load_favicon_bytes() -> bytes:
    """Read and cache the favicon SVG bytes in memory."""
    return FAVICON_PATH.read_bytes()


_etag_matches = etag_matches


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Rate-limit-exempt liveness probe for container healthchecks."""
    return {"status": "ok", "version": __version__}


@router.get("/favicon.ico")
async def favicon(request: Request) -> Response:
    """Serve favicon with a stable ETag so the browser revalidates on return visits.

    First visit  -> no If-None-Match -> 200 (full body).
    Return visit -> If-None-Match matches -> 304 (cached, no body).
    The X-Favicon-Revalidated header lets client-side JS distinguish 304 responses
    despite the Fetch API transparently converting 304 into status 200.
    """
    if _etag_matches(request.headers.get("if-none-match"), FAVICON_ETAG):
        return Response(
            status_code=304,
            headers={
                "ETag": FAVICON_ETAG,
                "Cache-Control": "public, max-age=31536000",
                "X-Favicon-Revalidated": "true",
            },
        )
    content = _load_favicon_bytes()
    return Response(
        content=content,
        media_type="image/svg+xml",
        headers={
            "ETag": FAVICON_ETAG,
            "Cache-Control": "public, max-age=31536000",
            "X-Favicon-Revalidated": "false",
        },
    )


@router.get("/", response_class=HTMLResponse)
@limiter.limit(PAGE)
async def index(request: Request) -> Response:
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
    hl: HLID | None = None
    if cookie_val:
        with contextlib.suppress(ValueError):
            hl = HLID(value=cookie_val, secret=HLID_SECRET)

    if hl is None:
        hl = HLID(secret=HLID_SECRET)

    # Record the visit in state
    await add_visit(hl)
    await add_ip_visit(phase1["ip"], cookie=str(hl), fingerprint=None)

    response = templates.TemplateResponse(
        request,
        "index.html",
        {
            "phase1": phase1,
            "svg_icons": load_svg_icons(),
            "xsleak_targets": XSLEAK_TARGETS,
            "xsleak_targets_client": client_xsleak_targets(),
            "na": "—",
        },
    )
    response.set_cookie(
        key="wsp_uid",
        value=str(hl),
        max_age=COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        secure=is_https_request(request),
        samesite="lax",
    )
    return response
