import ipaddress
import os
import secrets
import tempfile
from pathlib import Path

from app.lib.logger import get_logger

logger = get_logger("wsp.config")

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

# Directory containing GeoLite2-City.mmdb and GeoLite2-ASN.mmdb
MMDB_DIR: Path = Path(os.getenv("MMDB_DIR", "/data/maxmind"))

# IPinfo.io token — optional; intel card degrades gracefully when absent
IPINFO_TOKEN: str = os.getenv("IPINFO_TOKEN", "")


# State directory for visitor persistence.
# Probe /data/state -> <repo>/data -> /tmp/whoami-startpage-data so read-only
# containers without volume mounts still start and serve requests cleanly.
def _is_writable_path(path: Path) -> bool:
    """Return True if path (or its nearest existing ancestor) is a writable directory."""
    try:
        target = path
        while not target.exists():
            if target.parent == target:
                return False
            target = target.parent
        if not target.is_dir():
            return False
        if not os.access(target, os.W_OK | os.X_OK):
            return False
        return not (
            hasattr(os, "statvfs") and hasattr(os, "ST_RDONLY") and os.statvfs(target).f_flag & os.ST_RDONLY != 0
        )
    except OSError:
        return False


def resolve_default_state_dir(candidates: tuple[Path, ...] | None = None) -> Path:
    """Select the first writable default state directory, falling back to /tmp."""
    fallback = Path(tempfile.gettempdir()) / "whoami-startpage-data"
    search = candidates or (
        Path("/data/state"),
        Path(__file__).resolve().parent.parent.parent / "data",
        fallback,
    )
    for candidate in search:
        if _is_writable_path(candidate):
            return candidate
    return search[-1]


_env_state_dir = os.getenv("STATE_DIR", "").strip()
STATE_DIR: Path = Path(_env_state_dir) if _env_state_dir else resolve_default_state_dir()

# Enable/disable persistent JSON state writes (set false for strict stateless mode)
STATE_ENABLED: bool = os.getenv("STATE_ENABLED", "true").strip().lower() not in ("false", "0", "no")

DEFAULT_STATE_RETENTION_DAYS = 30


def parse_state_retention_days(raw: str) -> int:
    """Parse STATE_RETENTION_DAYS into a non-negative int (0 disables pruning)."""
    token = raw.strip()
    if not token:
        return DEFAULT_STATE_RETENTION_DAYS
    try:
        value = int(token)
        if value < 0:
            raise ValueError("negative retention")
        return value
    except ValueError:
        logger.warning("invalid_state_retention_days", extra={"value": token})
        return DEFAULT_STATE_RETENTION_DAYS


STATE_RETENTION_DAYS: int = parse_state_retention_days(
    os.getenv("STATE_RETENTION_DAYS", str(DEFAULT_STATE_RETENTION_DAYS))
)

# Secret key for HLID signature validation (minimum 16 characters).
# Never fall back to a hardcoded static secret: generate an ephemeral per-process
# CSPRNG secret with a warning when unset.
MIN_HLID_SECRET_LEN = 16
_env_hlid_secret = os.getenv("HLID_SECRET", "").strip()
if _env_hlid_secret:
    if len(_env_hlid_secret) < MIN_HLID_SECRET_LEN:
        raise ValueError(f"HLID_SECRET must be at least {MIN_HLID_SECRET_LEN} characters long")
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
