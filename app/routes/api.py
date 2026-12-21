import asyncio
import weakref
from typing import Annotated, Any

import cachetools
import httpx
from fastapi import APIRouter, Body, Request
from fastapi.responses import Response
from hlid import HLID

from app.lib.config import HLID_SECRET, IPINFO_TOKEN
from app.lib.logger import get_logger
from app.lib.network import etag_matches, get_client_ip, is_public_ip, is_trusted_proxy, parse_valid_ip
from app.lib.rate_limit import API_HEAVY, API_LIGHT, limiter
from app.lib.state import add_fingerprint_data, add_ip_visit, add_thumbmark_visit
from app.routes import extract_phase1

# IPinfo cache and client constants
IPINFO_CACHE_MAX_SIZE = 1000
IPINFO_CACHE_TTL_SECONDS = 86400  # 24 hours
HTTP_CLIENT_TIMEOUT_SECONDS = 10.0
MAX_PAYLOAD_TYPE_LEN = 64
PROBE_ETAG = '"wsp-cache-probe-v1"'

IPINFO_CACHE: cachetools.TTLCache[str, dict[str, Any]] = cachetools.TTLCache(
    maxsize=IPINFO_CACHE_MAX_SIZE, ttl=IPINFO_CACHE_TTL_SECONDS
)

_http_client: httpx.AsyncClient | None = None
_intel_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


def get_http_client() -> httpx.AsyncClient:
    """Return the shared pooled AsyncClient for outbound IPinfo requests."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(timeout=HTTP_CLIENT_TIMEOUT_SECONDS)
    return _http_client


async def close_http_client() -> None:
    """Close and clear the shared AsyncClient (called on shutdown)."""
    global _http_client
    client = _http_client
    _http_client = None
    if client is not None and not client.is_closed:
        await client.aclose()


def _get_intel_lock(ip: str) -> asyncio.Lock:
    """Return a weakly-referenced per-IP lock to coalesce concurrent lookups."""
    lock = _intel_locks.get(ip)
    if lock is None:
        lock = asyncio.Lock()
        _intel_locks[ip] = lock
    return lock


STANDARD_IPINFO_KEYS = {
    "ip",
    "hostname",
    "anycast",
    "city",
    "region",
    "country",
    "loc",
    "org",
    "postal",
    "timezone",
}

logger = get_logger()
router = APIRouter(prefix="/api")


@router.get("/probe/etag")
@limiter.limit(API_LIGHT)
async def probe_etag(request: Request) -> Response:
    """Dedicated ETag cache-revalidation probe decoupled from automatic /favicon.ico caching."""
    if etag_matches(request.headers.get("if-none-match"), PROBE_ETAG):
        return Response(
            status_code=304,
            headers={
                "ETag": PROBE_ETAG,
                "Cache-Control": "private, max-age=31536000",
                "X-Cache-Probe-Revalidated": "true",
            },
        )
    return Response(
        content=b"ok",
        media_type="text/plain",
        headers={
            "ETag": PROBE_ETAG,
            "Cache-Control": "private, max-age=31536000",
            "X-Cache-Probe-Revalidated": "false",
        },
    )


@router.get("/me")
@limiter.limit(API_LIGHT)
async def me(request: Request) -> dict[str, Any]:
    return extract_phase1(request)


@router.get("/intel")
@limiter.limit(API_HEAVY)
async def intel(request: Request) -> dict[str, Any]:
    raw_ip = get_client_ip(request)
    normalized_ip = parse_valid_ip(raw_ip)

    result: dict[str, Any] = {
        "ip": normalized_ip or raw_ip,
        "source": None,
        "data": None,
        "error": None,
    }

    if normalized_ip is None:
        result["error"] = "Invalid IP address"
        return result

    if not is_public_ip(normalized_ip):
        result["error"] = "Private or non-routable IP address"
        return result

    # Return cached result if available
    if normalized_ip in IPINFO_CACHE:
        logger.debug("ipinfo_cache_hit", extra={"ip": normalized_ip})
        return IPINFO_CACHE[normalized_ip]

    if not IPINFO_TOKEN:
        result["error"] = "IPINFO_TOKEN not configured"
        return result

    lock = _get_intel_lock(normalized_ip)
    async with lock:
        if normalized_ip in IPINFO_CACHE:
            logger.debug("ipinfo_cache_hit", extra={"ip": normalized_ip})
            return IPINFO_CACHE[normalized_ip]

        try:
            client = get_http_client()
            resp = await client.get(
                f"https://ipinfo.io/{normalized_ip}",
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {IPINFO_TOKEN}",
                },
            )

            # Check for rate limit status code 429
            if resp.status_code == 429:
                try:
                    data = resp.json()
                    error_info = data.get("error", {})
                    title = error_info.get("title", "Rate limit hit") if isinstance(error_info, dict) else "Rate limit"
                    msg = (
                        error_info.get("message", "Sign up at ipinfo.io")
                        if isinstance(error_info, dict)
                        else "Rate limit exceeded"
                    )
                    result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
                except Exception:
                    result["error"] = "IPinfo API Rate Limit (429)"
                logger.warning("ipinfo_rate_limit", extra={"ip": normalized_ip, "error": result["error"]})
                return result

            resp.raise_for_status()
            data = resp.json()

            # Check for error/rate-limit in JSON body (e.g. status 200 or 429 inside JSON)
            if "error" in data or data.get("status") == 429:
                error_info = data.get("error", {})
                title = error_info.get("title", "Rate limit hit") if isinstance(error_info, dict) else "Rate limit hit"
                msg = (
                    error_info.get("message", "Sign up at ipinfo.io")
                    if isinstance(error_info, dict)
                    else "Rate limit exceeded"
                )
                result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
                logger.warning("ipinfo_rate_limit", extra={"ip": normalized_ip, "error": result["error"]})
                return result

            result["source"] = "ipinfo.io"

            # Copy all fields dynamically (excluding common meta fields like "status" / "error" / "readme")
            clean_data = {k: v for k, v in data.items() if k not in ("status", "error", "readme")}
            result["data"] = clean_data

            # Identify missing and added keys
            response_keys = set(clean_data.keys())
            missing_keys = STANDARD_IPINFO_KEYS - response_keys
            added_keys = response_keys - STANDARD_IPINFO_KEYS

            if missing_keys:
                logger.info(
                    "ipinfo_missing_keys",
                    extra={"ip": normalized_ip, "missing_keys": list(missing_keys)},
                )
            if added_keys:
                logger.info(
                    "ipinfo_added_keys",
                    extra={"ip": normalized_ip, "added_keys": list(added_keys)},
                )

            IPINFO_CACHE[normalized_ip] = result
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                try:
                    data = exc.response.json()
                    error_info = data.get("error", {})
                    title = (
                        error_info.get("title", "Rate limit hit") if isinstance(error_info, dict) else "Rate limit hit"
                    )
                    msg = (
                        error_info.get("message", "Sign up at ipinfo.io")
                        if isinstance(error_info, dict)
                        else "Rate limit exceeded"
                    )
                    result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
                except Exception:
                    result["error"] = "IPinfo API Rate Limit (429)"
                logger.warning("ipinfo_rate_limit", extra={"ip": normalized_ip, "error": result["error"]})
            else:
                logger.warning(
                    "ipinfo_http_error",
                    extra={"ip": normalized_ip, "status_code": exc.response.status_code, "error": str(exc)},
                )
                result["error"] = f"IPinfo upstream error (HTTP {exc.response.status_code})"
        except Exception as exc:
            logger.warning("ipinfo_request_failed", extra={"ip": normalized_ip, "error": str(exc)})
            result["error"] = "IPinfo lookup failed"

    return result


@router.post("/receive")
@limiter.limit(API_LIGHT)
async def receive(
    request: Request,
    payload: Annotated[dict[str, Any] | None, Body()] = None,
) -> dict[str, str]:
    body: dict[str, Any] = payload if payload is not None else {}
    ip = get_client_ip(request)
    trusted = is_trusted_proxy(request.client.host if request.client else None)

    logger.info(
        "client_observables",
        extra={
            "client_ip": ip,
            "ja3_hash": request.headers.get("cf-ja3-hash") if trusted else None,
            "payload": body,
        },
    )

    cookie_val = request.cookies.get("wsp_uid")
    hl_str = "unknown"
    payload_type_raw = body.get("type", "unknown")
    if isinstance(payload_type_raw, str):
        cleaned_type = "".join(ch for ch in payload_type_raw.strip() if ord(ch) >= 32 and ord(ch) != 127)
        payload_type = cleaned_type[:MAX_PAYLOAD_TYPE_LEN] if cleaned_type else "unknown"
    else:
        payload_type = "unknown"
    payload_data_raw = body.get("data", {})
    payload_data = payload_data_raw if isinstance(payload_data_raw, dict) else {}

    thumbmark_hash: str | None = None
    if payload_type == "thumbmark":
        tm_val = payload_data.get("thumbmark")
        if isinstance(tm_val, str):
            thumbmark_hash = tm_val
    elif payload_type == "batch":
        tm_section = payload_data.get("thumbmark")
        if isinstance(tm_section, dict):
            tm_val = tm_section.get("thumbmark")
            if isinstance(tm_val, str):
                thumbmark_hash = tm_val

    if cookie_val:
        try:
            hl = HLID(value=cookie_val, secret=HLID_SECRET)
            hl_str = str(hl)
            await add_fingerprint_data(hl, payload_type, payload_data)
            if thumbmark_hash:
                await add_thumbmark_visit(thumbmark_hash, hl_str)
        except ValueError as e:
            logger.warning("invalid_cookie_signature", extra={"cookie_len": len(cookie_val), "error": str(e)})

    # GET / already records the IP visit for valid wsp_uid cookies; only append here
    # when enriching with a ThumbmarkJS hash or when no valid cookie is present.
    if thumbmark_hash is not None or hl_str == "unknown":
        await add_ip_visit(ip, cookie=hl_str, fingerprint=thumbmark_hash)

    return {"status": "ok"}
