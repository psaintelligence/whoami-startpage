# architecture.md

Guidance for AI coding agents working in the `whoami-startpage` repository.

---

## Documentation Hierarchy

1. **`.agents/README.md`** — Agent index, active rules, skills, workflows, and project spec.
2. **`.agents/rules/*.md`** — Hard constraints (must always be obeyed).
3. **`.agents/context/*.md`** — Project context and architectural rationale (this file).
4. **`.agents/workflows/*.md`** — Step-by-step procedures for common tasks.
5. **`README.md`** (project root) — Human-readable overview and setup.

When documentation conflicts, rules > context > workflows > project README.

---

## Project Overview

`whoami-startpage` is a **single-page "session health check" start page**.
It shows the user what the internet can observe about their browser session:
IP address, HTTP/TLS fingerprint data, GeoIP/ASN, browser observables, storage counters,
and client-side login-status inferences (XS-Leak demo).

Key properties:

- **Lightweight JSON state persistence (no database server).** Visits, fingerprint snapshots, IP/cookie correlations, and startup disk/inode metrics are persisted atomically as bounded, partitioned JSON files under `STATE_DIR` (backed by HMAC-signed `wsp_uid` HLID cookies).
- **Speed-first.** Phase 1 data is rendered synchronously with the initial HTML. Slower checks run asynchronously via JS/fetch and fill in skeleton placeholders.
- **Clean UI.** Bright, modern, purely informational. No "hacker/dark web" aesthetic.
- **Educational security demo.** Some headers (frame-ancestors, referrer-policy) are intentionally relaxed so the tool can demonstrate fingerprinting/XS-Leaks while enforcing `script-src 'self'`, `style-src 'self'`, `X-Content-Type-Options: nosniff`, `TrustedHostMiddleware`, and a true streaming 128 KB body limit.

---

## Core Architectural Principles

1. **Minimal dependencies.** Prefer Python stdlib + FastAPI + small, focused libraries. Frontend is vanilla JS/CSS; no SPA framework.
2. **Synchronous where latency matters, async where I/O matters.**
   - Server-side request parsing, GeoIP lookup, and template rendering are synchronous so the first byte is fast.
   - External IP intel (`ipinfo.io`) and JSON file writes (`asyncio.to_thread`) are async.
3. **Defense in depth for the *tool*, not against it.** Security headers allow the demo behavior (external images from probed login domains, framing, referrer leakage) while blocking XSS, inline style injection, proxy header spoofing, path traversal, and body-size DoS.
4. **Python 3.13 modern syntax.** Native unions (`X | None`), built-in generics (`list[X]`, `dict[K, V]`), no `from __future__ import annotations`.
5. **No local `.venv`.** Virtual environment lives at `${HOME}/.local/venvs/whoami-startpage`; uv cache at `/tmp/.uv-cache-whoami-startpage`.

---

## Technology Stack

### Core Infrastructure

| Layer | Choice | Notes |
| --- | --- | --- |
| Language | Python 3.13+ | `.python-version` pins `3.13`; `pyproject.toml` enforces `>=3.13`. |
| Web framework | FastAPI | `app/main.py` manages lifespan, mounts static files, wires routers + middleware. |
| Server | Uvicorn | Standard ASGI server; reload in dev. |
| Templating | Jinja2 | `app/templates/` HTML components + `index.html`. |
| Static assets | Vanilla JS/CSS | `app/static/js/` and `app/static/css/`. |
| GeoIP | `geoip2` + local MaxMind MMDB | `MMDB_DIR` (default `/data/maxmind`) with `mtime`/`ino` hot-reload and shutdown cleanup. |
| IP intel | ipinfo.io (optional) | `IPINFO_TOKEN` via `Authorization: Bearer`; public IPs only, 24h TTL cache. |
| State persistence | Partitioned JSON + `hlid` | `STATE_DIR`; atomic temp-file writes, weak-referenced locks, strict path validation. |
| Rate limiting | `slowapi` / `limits` | Per-endpoint tiers (`PAGE` 30/min, `API_LIGHT` 60/min on `/api/me` & `/api/receive`, `API_HEAVY` 30/min on `/api/intel`). |
| Logging | `python-json-logger` | Structured JSON to stdout with `timestamp`, `level`, `client_ip`, `ja3_hash`, etc. |

### Development Tooling

| Tool | Purpose | Config |
| --- | --- | --- |
| `uv` | Package management / virtual env | No local `.venv`; wrapper at `scripts/uv-exec`; 14-day `exclude-newer`. |
| `ruff` | Linter & formatter | `target-version = "py313"`, `line-length = 120`. |
| `basedpyright` | Static type checking | `typeCheckingMode = "standard"` across `app` and `tests`. |
| `pytest` + `pytest-asyncio` | Test runner | `tests/` mirrors `app/` structure. |

---

## Repository Structure

```text
whoami-startpage/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app, lifespan (startup health + GeoIP cleanup), middleware, routers
│   ├── routes/
│   │   ├── __init__.py         # extract_phase1() shared by pages & API
│   │   ├── pages.py            # GET /, GET /favicon.ico, GET /healthz (Jinja2 render, HLID cookie, SVG icon injection)
│   │   └── api.py              # GET /api/me, GET /api/probe/etag, GET /api/intel (shared AsyncClient + singleflight), POST /api/receive (single + batch)
│   ├── lib/
│   │   ├── config.py           # Env configuration (MMDB_DIR, STATE_DIR, STATE_ENABLED, STATE_RETENTION_DAYS, IPINFO_TOKEN, HLID_SECRET, TRUSTED_PROXIES, ALLOWED_HOSTS, COOKIE_SECURE)
│   │   ├── geoip.py            # MaxMind MMDB readers with mtime/ino reload & close_readers()
│   │   ├── logger.py           # JSON logger factory
│   │   ├── xsleak_targets.py   # Single-source registry of 7 live XS-Leak targets driving HTML, JS probes, CSP img-src, and favicon updater
│   │   ├── network.py          # Centralized proxy-aware client IP (rightmost-untrusted XFF), IP/ETag helpers, HTTPS detection
│   │   ├── rate_limit.py       # slowapi limiter definitions
│   │   ├── security.py         # Pure ASGI SecurityHeadersMiddleware + streaming 128 KB body cap
│   │   └── state.py            # Atomic JSON state persistence, 64-bucket flock, TTL pruning, startup disk health
│   ├── static/
│   │   ├── css/style.css
│   │   ├── img/*.svg           # Platform/service SVG icons + favicon.svg
│   │   └── js/                 # Vanilla JS modules (WSP state bus + batcher, Session Summary, Phase 2/3)
│   └── templates/
│       ├── index.html
│       └── component-*.html    # Reusable UI components
├── docker/
│   └── test.sh                 # Hardened container smoke test
├── tests/                      # pytest unit/integration + opt-in Playwright E2E suite
├── docs/                       # Standalone Zensical documentation project
├── scripts/
│   ├── uv-exec                 # uv wrapper enforcing env + no local venv
│   ├── vendor.env              # Single-sourced ThumbmarkJS version + SHA-256
│   ├── fetch-vendor.sh         # Vendors & SHA-256 verifies third-party JS (thumbmark.umd.js)
│   └── update-favicons.py
├── Dockerfile                  # Digest-pinned Python 3.13 slim + uv sync --locked --no-dev
├── docker-compose.yml          # app (127.0.0.1:8000) + maxmind_data_update
├── pyproject.toml
├── Makefile
└── .agents/                    # This directory
```

---

## Data Flow & Feature Phasing

### Phase 1: Instant Server-Side Data (synchronous)

The `extract_phase1(request)` helper in `app/routes/__init__.py` uses `app/lib/network.py` to parse the incoming `Request` and returns:

- **IP address** — `CF-Connecting-IP`, then `X-Forwarded-For` (honored only when direct peer matches `TRUSTED_PROXIES` and validated with `ipaddress.ip_address()`), falling back to `request.client.host`.
- **HTTP headers** — `User-Agent`, `Accept`, `Accept-Encoding`, `Accept-Language`, `Referer`, all `Sec-Fetch-*`.
- **TLS / transport** — `cf-ja3-hash`, `cf-ja4` from Cloudflare Managed Transform headers, plus ASGI `http_version`.
- **GeoIP/ASN** — local MaxMind lookup: city, country, ISP/ASN.

`GET /` injects this into the Jinja2 template, records cookie/IP visit state, and sets the `HttpOnly`, `SameSite=lax` (and `Secure` over HTTPS) `wsp_uid` HLID cookie. `GET /api/me` returns Phase 1 data as JSON.

### Phase 2: Client-Side Observables (async frontend)

After DOM ready, vanilla JS modules gather:

- **Browser observables** — Client Hints, platform, language/languages, vendor, CPU/memory, screen geometry, pixel ratio, timezone, connection type, DNT, cookies.
- **Privacy signals** — viewport/outer window, window position, touch points, PDF viewer, WebDriver flag, GPC, media devices, Permissions API states.
- **Storage observables** — `localStorage`, `sessionStorage`, `indexedDB`, cookies, Cache API visit counters, and favicon ETag revalidation status.
- **ThumbmarkJS fingerprint** — browser fingerprint hash plus detected OS/browser.

Each module `POST`s its payload to `POST /api/receive`, which logs structured JSON to stdout and updates bounded JSON state under `STATE_DIR`.

### Phase 3: External Intel & XS-Leaks (async frontend/backend)

Fills skeleton placeholders:

- **IP intel** — `GET /api/intel` validates the client IP is globally routable, queries `ipinfo.io` asynchronously with `Authorization: Bearer`, and caches successful results for 24 hours.
- **Login detection (XS-Leak)** — temporary hidden `<img>` probes point to auth-gated URLs with a redirect/continue parameter to a favicon and are removed from the DOM on `onload`/`onerror`/timeout. Active session → redirect to image → `onload`. No session → HTML login page/404 → `onerror`.

Probed platforms (16): Google, Microsoft, Facebook, Twitter/X, Telegram, Slack, Zoom, GitHub, Amazon, Reddit, Dropbox, LinkedIn, Instagram, Pinterest, Spotify, PayPal.

---

## Development Setup

**CRITICAL: NEVER create a local `.venv` folder in this repository.**

Always use `Makefile` targets or `./scripts/uv-exec`:

```bash
make lint
make typecheck
make test
make docs-build
```

For first-time setup, sync, etc., see `.agents/workflows/dev-setup.md`.

---

## Additional Documentation

- **[`.agents/README.md`](../README.md)** — Agent index, rules, skills, workflows, project spec.
- **[`development-phase.md`](development-phase.md)** — Pre-alpha development constraints.
- **[`architecture-decisions.md`](architecture-decisions.md)** — Architecture Decision Records (ADRs).
- **[`dev-setup.md`](../workflows/dev-setup.md)** — Detailed environment setup steps.
- **[`uv-commands.md`](../workflows/uv-commands.md)** — How to run uv correctly.
