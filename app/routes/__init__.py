from typing import Any

from fastapi import Request

from app.lib import geoip
from app.lib.network import get_client_ip, is_trusted_proxy


def extract_phase1(request: Request) -> dict[str, Any]:
    headers = request.headers
    ip = get_client_ip(request)
    trusted = is_trusted_proxy(request.client.host if request.client else None)

    return {
        "ip": ip,
        "ja3_hash": headers.get("cf-ja3-hash") if trusted else None,
        "ja4": headers.get("cf-ja4") if trusted else None,
        "user_agent": headers.get("user-agent"),
        "accept_language": headers.get("accept-language"),
        "accept": headers.get("accept"),
        "accept_encoding": headers.get("accept-encoding"),
        "referer": headers.get("referer"),
        "sec_fetch_site": headers.get("sec-fetch-site"),
        "sec_fetch_mode": headers.get("sec-fetch-mode"),
        "sec_fetch_dest": headers.get("sec-fetch-dest"),
        "sec_fetch_user": headers.get("sec-fetch-user"),
        "cf_ray": headers.get("cf-ray") if trusted else None,
        "cf_ipcountry": headers.get("cf-ipcountry") if trusted else None,
        "http_version": request.scope.get("http_version"),
        "geoip": geoip.lookup(ip),
    }
