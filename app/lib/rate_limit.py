from fastapi import FastAPI
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.lib.network import get_client_ip

# Rate limit presets
DEFAULT_LIMIT = "30/minute"
API_LIGHT = "60/minute"  # for /api/me, /api/receive
API_HEAVY = DEFAULT_LIMIT  # for /api/intel (external API call)
PAGE = DEFAULT_LIMIT  # for /
STATIC = "120/minute"  # for static assets

# Initialize rate limiter with centralized, proxy-aware client IP extraction
limiter = Limiter(key_func=get_client_ip, default_limits=[DEFAULT_LIMIT])


def init_rate_limiter(app: FastAPI) -> None:
    """Initialize rate limiting for the FastAPI application."""
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]


def get_rate_limiter() -> Limiter:
    """Return the rate limiter instance for dependency injection."""
    return limiter
