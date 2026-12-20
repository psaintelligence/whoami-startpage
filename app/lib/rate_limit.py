from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import FastAPI, Request

# Rate limit presets
DEFAULT_LIMIT = "30/minute"
API_LIGHT = "60/minute"  # for /api/intel, /api/receive
API_HEAVY = DEFAULT_LIMIT  # for /api/me
PAGE = DEFAULT_LIMIT  # for /
STATIC = "120/minute"  # for static assets (should not be needed often)


def get_client_ip(request: Request) -> str:
    """Extract client IP from request, respecting Cloudflare headers."""
    headers = dict(request.headers)
    ip = (
        headers.get("cf-connecting-ip")
        or headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )
    return ip


# Initialize rate limiter with client IP extraction
limiter = Limiter(key_func=get_client_ip, default_limits=[DEFAULT_LIMIT])


def init_rate_limiter(app: FastAPI) -> None:
    """Initialize rate limiting for the FastAPI application."""
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


def get_rate_limiter() -> Limiter:
    """Return the rate limiter instance for dependency injection."""
    return limiter
