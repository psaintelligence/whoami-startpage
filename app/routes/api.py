import httpx
import cachetools
from fastapi import APIRouter, Request, Body

from app.lib.config import IPINFO_TOKEN, HLID_SECRET
from app.lib.logger import get_logger
from hlid import HLID
from app.lib.state import add_fingerprint_data, add_thumbmark_visit, add_ip_visit
from app.routes import extract_phase1
from app.lib.rate_limit import limiter, API_LIGHT, API_HEAVY

# IPinfo cache and client constants
IPINFO_CACHE_MAX_SIZE = 1000
IPINFO_CACHE_TTL_SECONDS = 86400  # 24 hours
HTTP_CLIENT_TIMEOUT_SECONDS = 10.0

IPINFO_CACHE = cachetools.TTLCache(maxsize=IPINFO_CACHE_MAX_SIZE, ttl=IPINFO_CACHE_TTL_SECONDS)

MAX_PAYLOAD_SIZE = 128 * 1024  # 128 KB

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


@router.get("/me")
@limiter.limit(API_HEAVY)
async def me(request: Request):
    return extract_phase1(request)


@router.get("/intel")
@limiter.limit(API_LIGHT)
async def intel(request: Request):
    headers = dict(request.headers)
    ip = (
        headers.get("cf-connecting-ip")
        or headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )

    # Return cached result if available
    if ip in IPINFO_CACHE:
        logger.debug("ipinfo_cache_hit", extra={"ip": ip})
        return IPINFO_CACHE[ip]

    result: dict = {"ip": ip, "source": None, "data": None, "error": None}

    if not IPINFO_TOKEN:
        result["error"] = "IPINFO_TOKEN not configured"
        return result

    try:
        async with httpx.AsyncClient(timeout=HTTP_CLIENT_TIMEOUT_SECONDS) as client:
            resp = await client.get(
                f"https://ipinfo.io/{ip}",
                params={"token": IPINFO_TOKEN},
                headers={"Accept": "application/json"},
            )
            
            # Check for rate limit status code 429
            if resp.status_code == 429:
                try:
                    data = resp.json()
                    error_info = data.get("error", {})
                    title = error_info.get("title", "Rate limit hit")
                    msg = error_info.get("message", "Sign up at ipinfo.io")
                    result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
                except Exception:
                    result["error"] = "IPinfo API Rate Limit (429)"
                logger.warning("ipinfo_rate_limit", extra={"ip": ip, "error": result["error"]})
                return result

            resp.raise_for_status()
            data = resp.json()
            
            # Check for error/rate-limit in JSON body (e.g. status 200 or 429 inside JSON)
            if "error" in data or data.get("status") == 429:
                error_info = data.get("error", {})
                title = error_info.get("title", "Rate limit hit") if isinstance(error_info, dict) else "Rate limit hit"
                msg = error_info.get("message", "Sign up at ipinfo.io") if isinstance(error_info, dict) else str(error_info)
                result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
                logger.warning("ipinfo_rate_limit", extra={"ip": ip, "error": result["error"]})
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
                    extra={"ip": ip, "missing_keys": list(missing_keys)}
                )
            if added_keys:
                logger.info(
                    "ipinfo_added_keys",
                    extra={"ip": ip, "added_keys": list(added_keys)}
                )

            # Cache successful result (skip "unknown" IP placeholder and errors)
            if ip != "unknown":
                IPINFO_CACHE[ip] = result
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            try:
                data = exc.response.json()
                error_info = data.get("error", {})
                title = error_info.get("title", "Rate limit hit")
                msg = error_info.get("message", "Sign up at ipinfo.io")
                result["error"] = f"IPinfo API Rate Limit: {title} - {msg}"
            except Exception:
                result["error"] = "IPinfo API Rate Limit (429)"
            logger.warning("ipinfo_rate_limit", extra={"ip": ip, "error": result["error"]})
        else:
            result["error"] = f"HTTP {exc.response.status_code}"
    except Exception as exc:
        result["error"] = str(exc)

    return result


@router.post("/receive")
@limiter.limit(API_LIGHT)
async def receive(
    request: Request,
    payload: dict = Body(default={}, max_length=MAX_PAYLOAD_SIZE),
):
    headers = dict(request.headers)
    ip = (
        headers.get("cf-connecting-ip")
        or headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )

    logger.info(
        "client_observables",
        extra={
            "client_ip": ip,
            "ja3_hash": headers.get("cf-ja3-hash"),
            "payload": payload,
        },
    )

    cookie_val = request.cookies.get("wsp_uid")
    hl_str = "unknown"
    thumbmark_hash = None
    if payload.get("type") == "thumbmark":
        thumbmark_hash = payload.get("data", {}).get("thumbmark")

    if cookie_val:
        try:
            hl = HLID(value=cookie_val, secret=HLID_SECRET)
            hl_str = str(hl)
            await add_fingerprint_data(hl, payload.get("type", "unknown"), payload.get("data", {}))
            if thumbmark_hash:
                await add_thumbmark_visit(thumbmark_hash, hl_str)
        except ValueError as e:
            logger.warning("invalid_cookie_signature", extra={"cookie_value": cookie_val, "error": str(e)})

    await add_ip_visit(ip, cookie=hl_str, fingerprint=thumbmark_hash)

    return {"status": "ok"}
