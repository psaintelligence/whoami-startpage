FROM python:3.13-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Install Python dependencies — cached layer, only rebuilds when pyproject.toml changes
COPY pyproject.toml .
RUN mkdir -p app && touch app/__init__.py && \
    uv pip install --system --no-cache .

# Install curl for vendored JS asset download
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Copy application source
COPY app/ ./app/

# Vendor third-party JS assets — must come AFTER COPY so downloads are not overwritten
# ThumbmarkJS — https://github.com/thumbmarkjs/thumbmarkjs
ARG THUMBMARK_VERSION=1.10.0
RUN curl -fsSL "https://cdn.jsdelivr.net/npm/@thumbmarkjs/thumbmarkjs@${THUMBMARK_VERSION}/dist/thumbmark.umd.js" \
    -o app/static/js/thumbmark.umd.js

# Create non‑root user and set permissions
# UID 1000 matches typical first non‑system user on Linux hosts
RUN mkdir -p /data && \
    useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app && \
    chown -R appuser:appuser /data

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
