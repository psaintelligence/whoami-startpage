import ipaddress

from fastapi import Request

from app.lib import config


def parse_valid_ip(value: str | None) -> str | None:
    """Validate and normalize an IPv4/IPv6 string, returning None when invalid."""
    if not value:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        return str(ipaddress.ip_address(stripped))
    except ValueError:
        return None


def is_public_ip(ip: str) -> bool:
    """Return True only for globally routable unicast IP addresses."""
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return False
    return addr.is_global and not addr.is_multicast


def is_trusted_proxy(peer_host: str | None) -> bool:
    """Return True if the direct TCP peer IP is inside configured TRUSTED_PROXIES."""
    if not peer_host:
        return False
    try:
        addr = ipaddress.ip_address(peer_host.strip())
    except ValueError:
        return False

    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [addr]
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        candidates.append(addr.ipv4_mapped)

    return any(candidate in net for candidate in candidates for net in config.TRUSTED_PROXIES)


def _extract_xff_client_ip(xff_raw: str) -> str | None:
    """Return the rightmost IP not in TRUSTED_PROXIES from an X-Forwarded-For header."""
    valid_ips: list[str] = []
    for part in xff_raw.split(","):
        parsed = parse_valid_ip(part)
        if parsed is not None:
            valid_ips.append(parsed)
    if not valid_ips:
        return None
    for candidate in reversed(valid_ips):
        if not is_trusted_proxy(candidate):
            return candidate
    return valid_ips[0]


def get_client_ip(request: Request) -> str:
    """Extract the client IP, honoring proxy headers only from trusted proxies."""
    peer_host = request.client.host if request.client else None

    if is_trusted_proxy(peer_host):
        cf_ip = parse_valid_ip(request.headers.get("cf-connecting-ip"))
        if cf_ip is not None:
            return cf_ip

        xff_raw = request.headers.get("x-forwarded-for", "")
        if xff_raw:
            xff_client = _extract_xff_client_ip(xff_raw)
            if xff_client is not None:
                return xff_client

    if peer_host:
        return parse_valid_ip(peer_host) or peer_host
    return "unknown"


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """Return True if an If-None-Match header matches etag per RFC 9110 weak comparison."""
    if not if_none_match:
        return False
    target_opaque = etag[2:] if etag.startswith("W/") else etag
    for raw_tag in if_none_match.split(","):
        tag = raw_tag.strip()
        if not tag:
            continue
        if tag == "*":
            return True
        candidate_opaque = tag[2:] if tag.startswith("W/") else tag
        if candidate_opaque == target_opaque:
            return True
    return False


def is_https_request(request: Request) -> bool:
    """Determine whether the request arrived over HTTPS (respecting COOKIE_SECURE)."""
    mode = config.COOKIE_SECURE
    if mode in ("true", "1", "yes"):
        return True
    if mode in ("false", "0", "no"):
        return False

    if request.url.scheme == "https":
        return True

    peer_host = request.client.host if request.client else None
    if is_trusted_proxy(peer_host):
        proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        return proto == "https"

    return False
