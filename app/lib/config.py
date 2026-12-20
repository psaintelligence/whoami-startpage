import ipaddress
import os
import secrets
from pathlib import Path

from app.lib.logger import get_logger

logger = get_logger("wsp.config")

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

# Directory containing GeoLite2-City.mmdb and GeoLite2-ASN.mmdb
MMDB_DIR: Path = Path(os.getenv("MMDB_DIR", "/data/maxmind"))

# IPinfo.io token — optional; intel card degrades gracefully when absent
IPINFO_TOKEN: str = os.getenv("IPINFO_TOKEN", "")

# State directory for visitor persistence
_default_state = "/data"
try:
    if not os.path.exists(_default_state):
        if not os.access("/", os.W_OK):
            _default_state = str(Path(__file__).parent.parent.parent / "data")
    elif not os.access(_default_state, os.W_OK):
        _default_state = str(Path(__file__).parent.parent.parent / "data")
except Exception:
    _default_state = str(Path(__file__).parent.parent.parent / "data")

STATE_DIR: Path = Path(os.getenv("STATE_DIR", _default_state))

# Secret key for HLID signature validation (minimum 16 characters).
# Never fall back to a hardcoded static secret: generate an ephemeral per-process
# CSPRNG secret with a warning when unset.
_env_hlid_secret = os.getenv("HLID_SECRET", "").strip()
if _env_hlid_secret:
    HLID_SECRET: str = _env_hlid_secret
else:
    HLID_SECRET = secrets.token_urlsafe(32)
    logger.warning(
        "hlid_secret_ephemeral",
        extra={
            "detail": "HLID_SECRET is not set; using an ephemeral per-process secret (cookies invalidate on restart)"
        },
    )

# CIDRs whose forwarding headers (CF-Connecting-IP, X-Forwarded-For, X-Forwarded-Proto) are trusted.
DEFAULT_TRUSTED_PROXIES = "127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7"


def parse_trusted_proxies(raw: str) -> tuple[IPNetwork, ...]:
    """Parse a comma-separated list of IP/CIDR entries into network objects."""
    networks: list[IPNetwork] = []
    for item in raw.split(","):
        token = item.strip()
        if not token:
            continue
        try:
            networks.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            logger.warning("invalid_trusted_proxy_entry", extra={"entry": token})
    return tuple(networks)


TRUSTED_PROXIES: tuple[IPNetwork, ...] = parse_trusted_proxies(os.getenv("TRUSTED_PROXIES", DEFAULT_TRUSTED_PROXIES))


def parse_allowed_hosts(raw: str) -> list[str]:
    """Parse a comma-separated list of Host header patterns for TrustedHostMiddleware."""
    hosts = [host.strip() for host in raw.split(",") if host.strip()]
    return hosts or ["*"]


ALLOWED_HOSTS: list[str] = parse_allowed_hosts(os.getenv("ALLOWED_HOSTS", "*"))

# Cookie Secure flag policy: "auto" (detect HTTPS / trusted X-Forwarded-Proto), "true", or "false".
COOKIE_SECURE: str = os.getenv("COOKIE_SECURE", "auto").strip().lower()
