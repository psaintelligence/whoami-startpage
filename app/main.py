from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from app.routes.api import router as api_router
from app.routes.pages import router as pages_router
from app.lib.security import SecurityHeadersMiddleware
from app.lib.rate_limit import init_rate_limiter

from app.lib.state import record_startup_health

@asynccontextmanager
async def lifespan(app: FastAPI):
    record_startup_health()
    yield

app = FastAPI(title="whoami-startpage", lifespan=lifespan)

# Rate limiting
init_rate_limiter(app)

# Security middleware
# TrustedHostMiddleware ensures host header matches allowed hosts
# In production behind Cloudflare, we can restrict to known hosts
# For now allow any host, but could be tightened.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
app.add_middleware(SecurityHeadersMiddleware)

app.mount(
    "/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static"
)

app.include_router(pages_router)
app.include_router(api_router)
