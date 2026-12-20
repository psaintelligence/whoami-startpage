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


def get_client_ip(request: Request) -> str:
    """Extract the client IP, honoring proxy headers only from trusted proxies."""
    peer_host = request.client.host if request.client else None

    if is_trusted_proxy(peer_host):
        cf_ip = parse_valid_ip(request.headers.get("cf-connecting-ip"))
        if cf_ip is not None:
            return cf_ip

        xff_raw = request.headers.get("x-forwarded-for", "")
        if xff_raw:
            xff_first = parse_valid_ip(xff_raw.split(",")[0])
            if xff_first is not None:
                return xff_first

    if peer_host:
        return parse_valid_ip(peer_host) or peer_host
    return "unknown"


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
