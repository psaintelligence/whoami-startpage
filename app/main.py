from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from app.lib import config
from app.lib.geoip import close_readers
from app.lib.rate_limit import init_rate_limiter
from app.lib.security import SecurityHeadersMiddleware
from app.lib.state import record_startup_health
from app.routes.api import router as api_router
from app.routes.pages import router as pages_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    record_startup_health()
    try:
        yield
    finally:
        close_readers()


app = FastAPI(title="whoami-startpage", lifespan=lifespan)

# Rate limiting
init_rate_limiter(app)

# Security middleware
# TrustedHostMiddleware restricts Host header values via ALLOWED_HOSTS env var
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.add_middleware(SecurityHeadersMiddleware)

app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

app.include_router(pages_router)
app.include_router(api_router)
