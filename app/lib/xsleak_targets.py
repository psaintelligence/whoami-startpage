"""Single-source registry of live cross-site XS-Leak exposure probe targets.

Only endpoints verified to remain reachable without unconditional 4xx/CORP blocks
or mandatory SameSite=Lax/Strict auth cookies are included. Modern browsers with
third-party cookie blocking/partitioning or strict SameSite defaults should report
"No Leak" even when logged in; a "Leaked" result indicates a genuinely leaky session.
"""

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True, slots=True)
class XSLeakTarget:
    key: str
    name: str
    probe_url: str
    favicon_domain: str
    csp_origins: tuple[str, ...]
    tooltip: str


XSLEAK_TARGETS: tuple[XSLeakTarget, ...] = (
    XSLeakTarget(
        key="microsoft",
        name="Microsoft",
        probe_url=(
            "https://login.live.com/login.srf?wa=wsignin1.0&wreply="
            f"{quote('https://www.bing.com/favicon.ico', safe='')}"
        ),
        favicon_domain="microsoft.com",
        csp_origins=("https://login.live.com", "https://www.bing.com"),
        tooltip=(
            "Microsoft's login.live.com uses SameSite=None cookies with wreply redirecting to a Bing favicon. "
            "Protected or logged-out browsers report No Leak; Leaked means cross-site session redirect succeeded."
        ),
    ),
    XSLeakTarget(
        key="amazon",
        name="Amazon",
        probe_url=(
            f"https://www.amazon.com/ap/signin?openid.return_to={quote('https://www.amazon.com/favicon.ico', safe='')}"
        ),
        favicon_domain="amazon.com",
        csp_origins=("https://www.amazon.com",),
        tooltip=(
            "Amazon's ap/signin endpoint redirects to a favicon via openid.return_to when a cross-site session "
            "cookie is sent. Protected or logged-out browsers report No Leak."
        ),
    ),
    XSLeakTarget(
        key="reddit",
        name="Reddit",
        probe_url=f"https://www.reddit.com/login/?dest={quote('https://www.redditstatic.com/favicon.ico', safe='')}",
        favicon_domain="reddit.com",
        csp_origins=("https://www.reddit.com", "https://www.redditstatic.com"),
        tooltip=(
            "Reddit's login endpoint redirects to a favicon via dest when a cross-site session cookie is sent. "
            "Protected or logged-out browsers report No Leak."
        ),
    ),
    XSLeakTarget(
        key="instagram",
        name="Instagram",
        probe_url=(
            f"https://www.instagram.com/accounts/login/?next={quote('https://www.instagram.com/favicon.ico', safe='')}"
        ),
        favicon_domain="instagram.com",
        csp_origins=("https://www.instagram.com",),
        tooltip=(
            "Instagram's login endpoint sets SameSite=None cookies and redirects via next if sent cross-site. "
            "Protected or logged-out browsers report No Leak."
        ),
    ),
    XSLeakTarget(
        key="pinterest",
        name="Pinterest",
        probe_url=(f"https://www.pinterest.com/login/?next={quote('https://www.pinterest.com/favicon.ico', safe='')}"),
        favicon_domain="pinterest.com",
        csp_origins=("https://www.pinterest.com", "https://*.pinterest.com"),
        tooltip=(
            "Pinterest may redirect to a regional subdomain (e.g., au.pinterest.com) and uses SameSite=None "
            "cookies. Protected or logged-out browsers report No Leak."
        ),
    ),
    XSLeakTarget(
        key="spotify",
        name="Spotify",
        probe_url=(
            f"https://accounts.spotify.com/en/login?continue={quote('https://open.spotify.com/favicon.ico', safe='')}"
        ),
        favicon_domain="accounts.spotify.com",
        csp_origins=("https://open.spotify.com", "https://accounts.spotify.com"),
        tooltip=(
            "Spotify's accounts login redirects to a favicon via continue if a cross-site session cookie is sent. "
            "Protected or logged-out browsers report No Leak."
        ),
    ),
    XSLeakTarget(
        key="telegram",
        name="Telegram",
        probe_url=f"https://my.telegram.org/auth?return={quote('https://my.telegram.org/favicon.ico', safe='')}",
        favicon_domain="telegram.org",
        csp_origins=("https://my.telegram.org",),
        tooltip=(
            "Telegram's my.telegram.org/auth endpoint redirects via return when a cross-site session cookie is "
            "attached. Protected or logged-out browsers report No Leak."
        ),
    ),
)


def csp_img_sources() -> str:
    """Return deduplicated, order-preserving external img-src origins for CSP."""
    origins: list[str] = []
    seen: set[str] = set()
    for target in XSLEAK_TARGETS:
        for origin in target.csp_origins:
            if origin not in seen:
                seen.add(origin)
                origins.append(origin)
    return " ".join(origins)


def known_svg_titles() -> dict[str, str]:
    """Return mapping of icon stem -> accessible display name."""
    return {target.key: target.name for target in XSLEAK_TARGETS}


def client_xsleak_targets() -> list[dict[str, str]]:
    """Return minimal JSON-serializable target list consumed by xsleak-exposures.js."""
    return [{"key": target.key, "name": target.name, "url": target.probe_url} for target in XSLEAK_TARGETS]


def favicon_domains() -> dict[str, str]:
    """Return mapping of icon stem -> domain for DuckDuckGo favicon updates."""
    return {target.key: target.favicon_domain for target in XSLEAK_TARGETS}
