
# `.agents/` — Agent Configuration

This directory governs agent behaviour for the `whoami-startpage` project. It contains four subdirectories:

| Path | Purpose |
|---|---|
| [`rules/`](./rules) | Hard constraints — always in effect. Violations are critical failures. |
| [`context/`](./context) | Project overview, architecture, and decision records. Read before making design changes. |
| [`workflows/`](./workflows) | Step-by-step procedures for setup, uv commands, and common tasks. |
| [`skills/`](./skills) | Optional skill modules — loaded on demand via the skill system. |

---

## Rules (always active)

Rules are non-negotiable. Read and obey at all times.

| Rule | File | Summary |
|---|---|---|
| `_dev/` off-limits | [`dev-directory.md`](./rules/dev-directory.md) | Never read, write, or reference `_dev/`. Treat as invisible. |
| No local `.venv` | [`environment.md`](./rules/environment.md) | venv at `${HOME}/.local/venvs/whoami-startpage`, cache at `/tmp/.uv-cache-whoami-startpage`, `UV_LINK_MODE=copy`. Use `scripts/uv-exec` wrapper. |
| Package age ≥ 14 days | [`package-age.md`](./rules/package-age.md) | Never install packages <14 days old. `[tool.uv] exclude-newer = "14 days ago"` enforced in `pyproject.toml`. |
| Python 3.13 annotations | [`python313-conventions.md`](./rules/python313-conventions.md) | Native `X \| None`, `list[X]`, `dict[K, V]`. No `Optional`/`Union`/`List`/`Dict`. No `from __future__ import annotations`. Ruff `UP` rules enforced. |

---

## Context (read before design changes)

Context files explain what the project is, how it is built, and why.

| File | Contains |
|---|---|
| [`context/architecture.md`](./context/architecture.md) | Stack, repo structure, data-flow phasing, core principles. |
| [`context/architecture-decisions.md`](./context/architecture-decisions.md) | Lightweight ADRs: Python 3.13, no local venv, file-backed JSON state design, sync Phase 1 / async Phase 3, image-redirect XS-Leak, lenient security headers, etc. |
| [`context/development-phase.md`](./context/development-phase.md) | Pre-alpha constraints: breaking changes allowed, no backward compatibility, refactor aggressively, keep docs current. |

---

## Workflows (procedures)

| File | Use for |
|---|---|
| [`workflows/dev-setup.md`](./workflows/dev-setup.md) | First-time setup, re-syncing deps, common dev commands (test, lint, format, run). |
| [`workflows/uv-commands.md`](./workflows/uv-commands.md) | Correct uv invocation patterns and why `scripts/uv-exec` exists. |

---

## Skills (load on demand)

Skills are invoked via the skill system. Load when task matches description.

| Skill | Trigger | Use for |
|---|---|---|
| [`caveman`](./skills/caveman/SKILL.md) | "caveman mode", "/caveman", "be brief", token efficiency | Ultra-compressed communication (lite / full / ultra / wenyan-* levels). Code/commits stay normal. |
| [`python-pro`](./skills/python-pro/SKILL.md) | Python dev, optimization, advanced patterns | Python 3.13+ modern features, uv, ruff, pydantic, FastAPI best practices. |
| [`python-patterns`](./skills/python-patterns/SKILL.md) | Framework selection, async, type hints, structure | Teaches Python decision-making thinking, not rote patterns. |
| [`architect-review`](./skills/architect-review/SKILL.md) | Architectural decisions, design review | Clean architecture, microservices, DDD, scalability, maintainability. |
| [`code-reviewer`](./skills/code-reviewer/SKILL.md) | Code quality assurance | AI-powered review, security, performance, production reliability. |
| [`docker-expert`](./skills/docker-expert/SKILL.md) | Dockerfile optimization, container issues | Multi-stage builds, image size, security hardening, Compose orchestration. |
| [`vulnerability-scanner`](./skills/vulnerability-scanner/SKILL.md) | Security analysis | OWASP 2025, supply chain, attack surface mapping, risk prioritization. Includes `checklists.md` + `scripts/security_scan.py`. |
| [`karpathy-guidelines`](./skills/karpathy-guidelines/SKILL.md) | Writing, reviewing, refactoring code | Behavioural guardrails: surgical changes, surface assumptions, verifiable success criteria. Reduces LLM coding mistakes. |

---

## Project Specification: "Session Health Check" Start Page

### 1. Project Overview

Build a lightweight, high-performance web application that serves as a "Daily Driver Start Page." The app inspects the user's browser session, network connection, and fingerprint observables, reporting them back in a clean, informative UI. The goal is to inform the user of their session's privacy and opsec footprint before they begin their daily web browsing.

**Design Philosophy:**
* **Speed First:** The initial page load and top-line data must be instantaneous. Slower tasks must run asynchronously without blocking the UI.
* **Lightweight JSON state:** Bounded, partitioned JSON files under `STATE_DIR` (cookie visits/fingerprints via signed `wsp_uid` HLID cookies, validated IP visits, ThumbmarkJS mappings, and startup disk/inode health); no relational database.
* **Clean UI:** Bright, modern, purely informational (resembling a clean medical chart or analytics dashboard). **Strictly avoid** "dark web," "hacker," or "spooky" themes.

### 2. Tech Stack & Infrastructure

* **Backend:** Python 3.13+, FastAPI, Uvicorn.
* **Frontend:** Vanilla JavaScript, HTML5, CSS3. No SPA framework, no Tailwind/Alpine by default; keep the payload minimal.
* **GeoIP:** Local MaxMind GeoLite2 City/ASN `.mmdb` files via `geoip2`.
* **IP Intel:** ipinfo.io (optional token via `IPINFO_TOKEN`).
* **Rate Limiting:** slowapi / limits.
* **Logging:** `python-json-logger` for structured JSON server logs to stdout.
* **Deployment:** Docker and Docker Compose.
* **Network:** External Cloudflare Tunnel (`cloudflared`) or reverse proxy sits in front of `127.0.0.1:8000`; Cloudflare Managed Transform headers (`CF-Connecting-IP`, `cf-ja3-hash`, `cf-ja4`, `cf-ray`, `cf-ipcountry`) provide IP, TLS fingerprints, and edge metadata only when the direct peer matches `TRUSTED_PROXIES`.

### 3. Data Flow & Feature Phasing

#### Phase 1: Instant Server-Side Data (synchronous)

When the user requests the page, the backend immediately parses the incoming request and serves the HTML populated with:

* **IP Address** — `CF-Connecting-IP` header, fallbacks to `X-Forwarded-For`, then `request.client.host`.
* **HTTP Headers** — standard headers (`User-Agent`, `Accept-Language`, all `Sec-Fetch-*`).
* **TLS/HTTP Fingerprints** — Cloudflare Managed Transform headers (`cf-ja3-hash`, `cf-ja4`).
* **Local GeoIP** — synchronous MaxMind GeoLite2 City/ASN lookup from local `.mmdb` files.

#### Phase 2: Client-Side Observables (async frontend)

After page load, vanilla JS gathers:

* **Browser APIs** — `navigator` properties (language, hardware concurrency, platform, connection type) and `screen` properties (resolution, color depth).
* **Storage APIs** — `localStorage`, `sessionStorage`, `indexedDB`, cookie count.
* **ThumbmarkJS** — vendored fingerprinting library generating a browser fingerprint.
* **Data Submission** — the frontend `POST`s results to `POST /api/receive` for structured JSON logging and bounded JSON persistence under `STATE_DIR`.

#### Phase 3: External Intel & XS-Leaks (async frontend/backend)

These checks take time and populate skeleton placeholders:

* **Deep IP Intel** — frontend calls `/api/intel`; FastAPI queries ipinfo.io asynchronously (24h cache) for VPN/Tor/Proxy/ASN data.
* **Login Detection (XS-Leaks)** — temporary hidden `<img>` tags load auth-gated URLs with a redirect-to-favicon parameter and clean up after settling. Active session → redirect to image → `onload`. No session → login page/404 → `onerror`. Platforms (16): Google, Microsoft, Facebook, Twitter/X, Telegram, Slack, Zoom, GitHub, Amazon, Reddit, Dropbox, LinkedIn, Instagram, Pinterest, Spotify, PayPal.

### 4. Backend Architecture & API Routes

**Core Endpoints:**

1. `GET /` — serves the main HTML page with Phase 1 data rendered server-side into Jinja2 templates.
2. `GET /api/me` — returns Phase 1 data as JSON.
3. `GET /api/intel` — triggers ipinfo.io lookup (cached, optional token).
4. `POST /api/receive` — accepts client-side observables, writes structured JSON logs, and updates bounded JSON state under `STATE_DIR`.

**Logging Standard:**
All FastAPI logs and `/api/receive` use `python-json-logger`. Logs include `timestamp`, `level`, `client_ip`, `ja3_hash`, and the message/payload.

### 5. Docker & Environment Configuration

`docker-compose.yml` defines:

1. `app` — FastAPI backend.
    * Built from `Dockerfile` (digest-pinned Python 3.13 slim + `uv sync --locked --no-dev`).
    * Mounts `maxmind_data` read-only at `/data/maxmind` and `./data` at `/data/state`.
    * Binds to `127.0.0.1:8000`.
2. `maxmind_data_update` — digest-pinned `maxmindinc/geoipupdate` container refreshing GeoLite2 databases every 72 hours.

### 6. Common Make Targets

```bash
make dev-setup    # vendor assets + uv sync
make vendor       # fetch & SHA-256 verify thumbmark.umd.js
make sync         # ./scripts/uv-exec sync --group dev
make lint         # ruff check + ruff format --check
make typecheck    # basedpyright
make test         # pytest suite
make docs-build   # zensical build --clean --strict
make run          # dev server on 127.0.0.1:8000 with hot-reload
make clean        # remove caches and build artifacts
make help         # show targets
```
