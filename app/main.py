from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.lib import config
from app.lib.geoip import close_readers
from app.lib.logger import get_logger
from app.lib.rate_limit import init_rate_limiter
from app.lib.security import SecurityHeadersMiddleware
from app.lib.state import prune_old_state, record_startup_health
from app.routes.api import close_http_client
from app.routes.api import router as api_router
from app.routes.pages import router as pages_router

logger = get_logger("wsp.main")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    record_startup_health()
    try:
        prune_old_state()
    except Exception as exc:
        logger.warning("state_prune_startup_failed", extra={"error": str(exc)})
    try:
        yield
    finally:
        await close_http_client()
        close_readers()


app = FastAPI(title="whoami-startpage", version=__version__, lifespan=lifespan)

# Rate limiting
init_rate_limiter(app)

# Security middleware
# TrustedHostMiddleware restricts Host header values via ALLOWED_HOSTS env var
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.add_middleware(SecurityHeadersMiddleware)

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

app.include_router(pages_router)
app.include_router(api_router)
