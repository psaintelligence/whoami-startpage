# syntax=docker/dockerfile:1

FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

LABEL org.opencontainers.image.title="whoami-startpage" \
      org.opencontainers.image.description="Session health check — see what the internet sees about you" \
      org.opencontainers.image.url="https://github.com/psaintelligence/whoami-startpage" \
      org.opencontainers.image.source="https://github.com/psaintelligence/whoami-startpage" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.authors="Nicholas de Jong <ndejong@psaintelligence.com>"

# Install pinned uv binary
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install locked production dependencies first for Docker layer caching
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Copy application source and package metadata
COPY README.md ./
COPY app/ ./app/
RUN uv sync --locked --no-dev

# Vendor and SHA-256 verify ThumbmarkJS without installing curl into the runtime image
# ThumbmarkJS — https://github.com/thumbmarkjs/thumbmarkjs
ARG THUMBMARK_VERSION=1.13.0
ARG THUMBMARK_SHA256=b4ac71c9b3d270df945293de7de9e2704c0725ce0275ffefe890647481170281
RUN python3 -c '\
import hashlib, pathlib, sys, urllib.request; \
ver = sys.argv[1]; expected = sys.argv[2]; \
url = f"https://cdn.jsdelivr.net/npm/@thumbmarkjs/thumbmarkjs@{ver}/dist/thumbmark.umd.js"; \
data = urllib.request.urlopen(url, timeout=30).read(); \
actual = hashlib.sha256(data).hexdigest(); \
assert actual == expected, f"SHA-256 mismatch: expected {expected}, got {actual}"; \
pathlib.Path("app/static/js/thumbmark.umd.js").write_bytes(data)' \
    "${THUMBMARK_VERSION}" "${THUMBMARK_SHA256}"

# Create non-root user and keep /app read-only to appuser (only /data/state is writable)
RUN mkdir -p /data/state /data/maxmind && \
    useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser && \
    chown -R appuser:appuser /data/state

USER 1000:1000

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
