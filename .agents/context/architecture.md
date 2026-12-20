# architecture.md

Guidance for AI coding agents working in the `whoami-startpage` repository.

---

## Documentation Hierarchy

1. **`.agent/README.md`** — Agent index, active rules, skills, workflows, and project spec.
2. **`.agent/rules/*.md`** — Hard constraints (must always be obeyed).
3. **`.agent/context/*.md`** — Project context and architectural rationale (this file).
4. **`.agent/workflows/*.md`** — Step-by-step procedures for common tasks.
5. **`README.md`** (project root) — Human-readable overview and setup.

When documentation conflicts, rules > context > workflows > project README.

---

## Project Overview

`whoami-startpage` is a **stateless, single-page "session health check" start page**.
It shows the user what the internet can observe about their browser session:
IP address, HTTP/TLS fingerprint data, GeoIP/ASN, browser observables, and
client-side login-status inferences (XS-Leak demo).

Key properties:

- **Stateless.** No database, no profiles, no history. Everything is computed on the fly from the current request or ephemeral caches.
- **Speed-first.** Phase 1 data is rendered synchronously with the initial HTML. Slower checks run asynchronously via JS/fetch and fill in skeleton placeholders.
- **Clean UI.** Bright, modern, purely informational. No "hacker/dark web" aesthetic.
- **Educational security demo.** Some headers (frame-ancestors, referrer-policy, strict CSP) are intentionally relaxed so the tool can demonstrate how fingerprinting/XS-Leaks work.

---

## Core Architectural Principles

1. **Minimal dependencies.** Prefer Python stdlib + FastAPI + small, focused libraries. Frontend is vanilla JS/CSS; no SPA framework.
2. **Synchronous where latency matters, async where I/O matters.**
   - Server-side request parsing, GeoIP lookup, and template rendering are synchronous so the first byte is fast.
   - External IP intel (`ipinfo.io`) is async and cached.
3. **Defense in depth for the *tool*, not against it.** Security headers deliberately allow the demo behavior (external images, framing, referrer leakage) while still blocking obvious malicious vectors (mixed content, unsafe inline scripts).
4. **Python 3.13 modern syntax.** Native unions (`X | None`), built-in generics (`list[X]`, `dict[K, V]`), no `from __future__ import annotations`.
5. **No local `.venv`.** Virtual environment lives at `${HOME}/.local/venvs/whoami-startpage`; uv cache at `/tmp/.uv-cache-whoami-startpage`.

---

## Technology Stack

### Core Infrastructure

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.13+ | `.python-version` pins `3.13`; `pyproject.toml` enforces `>=3.13`. |
| Web framework | FastAPI 0.115.5 | `app/main.py` mounts static files, wires routers + middleware. |
| Server | Uvicorn | Standard ASGI server; reload in dev. |
| Templating | Jinja2 | `app/templates/` HTML components + `index.html`. |
| Static assets | Vanilla JS/CSS | `app/static/js/` and `app/static/css/`. |
| GeoIP | geoip2 + local MaxMind MMDB | `MMDB_DIR` env points to `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb`. |
| IP intel | ipinfo.io (optional) | `IPINFO_TOKEN` env; async, 24h cache. Degrades gracefully if absent. |
| Rate limiting | slowapi / limits | Per-endpoint tiers (`PAGE`, `API_LIGHT`, `API_HEAVY`). |
| Logging | python-json-logger | Structured JSON to stdout with `timestamp`, `level`, `client_ip`, `ja3_hash`, etc. |

### Development Tooling

| Tool | Purpose | Config |
|---|---|---|
| `uv` | Package management / virtual env | No local `.venv`; wrapper at `scripts/uv-exec`. |
| `ruff` | Linter & formatter | `target-version = "py313"`, `line-length = 120`. |
| `pytest` + `pytest-asyncio` | Test runner | `tests/` mirrors `app/` structure. |

---

## Repository Structure

```text
whoami-startpage/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI factory, middleware, static mount, routers
│   ├── routes/
│   │   ├── __init__.py         # extract_phase1() shared by pages & API
│   │   ├── pages.py            # GET / (Jinja2 render + SVG icon injection)
│   │   └── api.py              # /api/me, /api/intel, /api/log-client
│   ├── lib/
│   │   ├── config.py           # MMDB_DIR, IPINFO_TOKEN env vars
│   │   ├── geoip.py            # MaxMind MMDB readers
│   │   ├── logger.py           # JSON logger factory
│   │   ├── rate_limit.py       # slowapi limiter definitions
│   │   └── security.py         # SecurityHeadersMiddleware + intentionally lenient CSP
│   ├── static/
│   │   ├── css/style.css
│   │   ├── img/*.svg           # Platform/service SVG icons
│   │   └── js/                 # Vanilla JS modules (see Phase 2/3 below)
│   └── templates/
│       ├── index.html
│       └── component-*.html    # Reusable UI components
├── tests/                      # pytest suite (66 tests)
├── scripts/
│   ├── uv-exec                 # uv wrapper enforcing env + no local venv
│   └── fetch-vendor.sh         # Vendors third-party JS (thumbmark.umd.js)
├── Dockerfile
├── docker-compose.yml          # app + cloudflared sidecar + geoip volume
├── pyproject.toml
├── Makefile
└── .agent/                     # This directory
```

---

## Data Flow & Feature Phasing

### Phase 1: Instant Server-Side Data (synchronous)

The `extract_phase1(request)` helper in `app/routes/__init__.py` parses the incoming `Request` and returns:

- **IP address** — `CF-Connecting-IP`, then `X-Forwarded-For`, then `request.client.host`.
- **HTTP headers** — selected headers including `User-Agent`, `Accept`, `Accept-Encoding`, `Accept-Language`, `Referer`, all `Sec-Fetch-*`.
- **TLS / transport** — `cf-ja3-hash`, `cf-ja4` from Cloudflare Managed Transform headers, plus ASGI `http_version`.
- **GeoIP/ASN** — local MaxMind lookup: city, country, ISP/ASN.

`GET /` injects this directly into the Jinja2 template; `GET /api/me` returns it as JSON.

### Phase 2: Client-Side Observables (async frontend)

After DOM ready, vanilla JS modules gather:

- **Browser observables** — language/languages, vendor, CPU/memory, screen geometry, pixel ratio, timezone, connection type, DNT/GPC, cookies.
- **Privacy signals** — viewport/outer window, window position, touch points, PDF viewer, WebDriver flag, media devices, Permissions API states.
- **Storage observables** — `localStorage`, `sessionStorage`, `indexedDB`, cookies, Cache API visit counters.
- **ThumbmarkJS fingerprint** — browser fingerprint hash plus detected OS/browser.

The frontend `POST`s the collected data to `/api/log-client` strictly for structured JSON logging.

### Phase 3: External Intel & XS-Leaks (async frontend/backend)

Fills skeleton placeholders:

- **IP intel** — `GET /api/intel` queries ipinfo.io asynchronously, 24h cache.
- **Login detection (XS-Leak)** — hidden `<img>` tags point to auth-gated URLs with a redirect/continue parameter to a favicon. Active session → server redirects to image → `onload`. No session → HTML login page/404 → `onerror`.

Current platforms: Google, Microsoft, Facebook, Twitter/X, Telegram, Slack, Zoom, GitHub, Amazon, Reddit, Dropbox.

---

## Development Setup

**⚠️ CRITICAL: NEVER create a local `.venv` folder in this repository.**

Always use the wrapper:

```bash
./scripts/uv-exec run pytest tests/ -v
```

For first-time setup, sync, etc., see `.agent/workflows/dev-setup.md`.

---

## Additional Documentation

- **[`.agent/README.md`](../README.md)** — Agent index, rules, skills, workflows, project spec.
- **[`development-phase.md`](development-phase.md)** — Pre-alpha development constraints.
- **[`architecture-decisions.md`](architecture-decisions.md)** — Architecture Decision Records (ADRs).
- **[`dev-setup.md`](../workflows/dev-setup.md)** — Detailed environment setup steps.
- **[`uv-commands.md`](../workflows/uv-commands.md)** — How to run uv correctly.
