# Whoami Startpage

[![Checks](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml)
[![Docs](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml)
![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue)
[![License](https://img.shields.io/badge/license-Apache--2.0-green.svg)](https://github.com/psaintelligence/whoami-startpage/blob/main/LICENSE)

Authored and maintained by **[PSA Intelligence Pte Ltd](https://www.psaintelligence.com)** — full documentation at **[psaintelligence.github.io/whoami-startpage](https://psaintelligence.github.io/whoami-startpage/)** *(early development, pre-1.0)*.

A lightweight session health check tool. Open it in your browser before you start browsing and see what the internet sees about you — your IP address, geolocation, ISP, TLS fingerprint, HTTP headers, browser properties, storage counters, and whether any major platforms detect you as logged in.

Designed to be clean and informative without the drama. Think of it as a medical chart, not a hacker terminal.

---

## What it reports

**Instant (server-side on page load)**
- **IP address** — resolved from trusted reverse-proxy headers (`CF-Connecting-IP`, then rightmost-untrusted `X-Forwarded-For`) when the direct peer is in `TRUSTED_PROXIES`, falling back to the direct connection IP.
- **Country (dual-source)** — Cloudflare edge (`cf-ipcountry`) and local MaxMind GeoLite2-City database; discrepancies between the two are surfaced as a signal.
- **City and ASN/ISP** — from local MaxMind GeoLite2 databases (`GeoLite2-City.mmdb`, `GeoLite2-ASN.mmdb`), refreshed automatically every 72 hours and hot-reloaded on update.
- **TLS fingerprints** — JA3 hash and JA4 injected by Cloudflare when it sits in front of the app.
- **HTTP request headers** — `User-Agent`, `Accept-Language`, `Accept`, `Accept-Encoding`, `Referer`, and `Sec-Fetch-*`.

**Async (client-side after load)**
- **Browser properties** — User-Agent Client Hints, platform, language, screen resolution, colour depth, CPU core count, device memory, connection type, timezone, Do Not Track, and cookie status.
- **Privacy & bot signals** — viewport/outer window dimensions, touch points, PDF viewer, WebDriver detection, Global Privacy Control, media devices, and Permissions API states.
- **Browser fingerprint** — [ThumbmarkJS](https://github.com/thumbmarkjs/thumbmarkjs) browser, OS, and system attributes hash (vendored and SHA-256 verified).
- **Session Summary & copy** — aggregates cross-card signals (location mismatch, IP intel flags, automation detection, storage discrepancies, opsec leak checks, and XS-Leak exposures) into a live overview card with a one-click **Copy** button for the JSON report.
- **Leak & Opsec checks** — offline-deterministic client checks for WebRTC local LAN IP exposure, WebGL GPU/renderer string, Canvas/Audio/Font fingerprint surfaces, Storage Quota, User-Agent vs. Client Hints/ThumbmarkJS consistency, and Timezone vs. IP GeoIP longitude consistency.
- **Storage observables** — tracks independent visit counters across cookies, `localStorage`, `sessionStorage`, IndexedDB, Cache API, and a dedicated `/api/probe/etag` ETag revalidation probe to detect selective clearing behaviors.
- **IP threat intelligence** — VPN, proxy, Tor, hosting flags, and org lookup via [IPinfo.io](https://ipinfo.io) (optional `IPINFO_TOKEN`, 24h cache, public IPs only).
- **XS-Leak exposures** — probes 7 surviving cross-site image-redirect endpoints (single-sourced from `app/lib/xsleak_targets.py`: Microsoft, Amazon, Reddit, Instagram, Pinterest, Spotify, and Telegram). Modern browsers with `SameSite=Lax` defaults and 3P cookie blocking/partitioning report **No Leak** even when logged in; dead/4xx/CORP-blocked/SameSite-protected endpoints (Google, Facebook, X, Slack, LinkedIn, PayPal, GitHub, Zoom, Dropbox) were pruned rather than silently returning false negatives.

### State Persistence & Logging

Client-side Phase 2 observables are batched into a single `POST /api/receive` payload, emitted as structured JSON logs to stdout, and persisted as partitioned JSON files under `STATE_DIR` (disable with `STATE_ENABLED=false`; auto-pruned on startup via `STATE_RETENTION_DAYS`):

- Signed `wsp_uid` (`HLID`, HMAC-authenticated with `HLID_SECRET`) cookie visits (`visits.json`, capped at 1,000) and fingerprint snapshots (`fingerprints.json`, capped at 20).
- Validated IPv4/IPv6 visit history (`ip/ipv4/...` and `ip/ipv6/...`, capped at 1,000 per IP).
- ThumbmarkJS hash-to-cookie visit mappings (`thumbprintjs/...`, capped at 1,000 per hash).
- Startup disk and inode health history (`app_state.json`).

---

## Architecture

```text
Browser
   │
   ├── GET /              → FastAPI renders HTML with Phase 1 data injected + sets signed wsp_uid cookie
   ├── GET /favicon.ico   → Cached SVG favicon
   ├── GET /healthz       → Rate-limit-exempt liveness probe ({status, version})
   ├── GET /api/probe/etag → Dedicated ETag cache-revalidation probe
   ├── GET /api/me        → Phase 1 data as JSON
   ├── GET /api/intel     → External IP threat lookup (IPinfo.io, Bearer auth, 24h cache, singleflight)
   └── POST /api/receive  → Accepts single or batched client observables (JSON stdout) & bounded JSON state
```

Two Docker Compose services:

| Service | Image | Role |
| --- | --- | --- |
| `app` | Built from `Dockerfile` | FastAPI application (`127.0.0.1:8000`); mounts `maxmind_data` read-only at `/data/maxmind` and `./data` at `/data/state` |
| `maxmind_data_update` | `maxmindinc/geoipupdate` (digest-pinned) | Downloads and refreshes MaxMind MMDB files every 72 hours into the `maxmind_data` volume |

If Cloudflare sits in front of the app (tunnel, proxied DNS, or Workers) via a trusted proxy peer, the `cf-*` headers populate automatically and enrich the output. The app runs cleanly without Cloudflare — those fields simply show `—`.

---

## Prerequisites

- Docker and Docker Compose (or Python 3.13+ and [`uv`](https://docs.astral.sh/uv/) for local dev)
- A free [MaxMind account](https://www.maxmind.com/en/geolite2/signup) for GeoIP database downloads
- An [IPinfo.io](https://ipinfo.io) token for the IP threat intelligence card (optional — the card degrades gracefully if not configured)

---

## Configuration

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `MAXMIND_ACCOUNT_ID` | *(unset)* | MaxMind account ID for `maxmind_data_update` |
| `MAXMIND_LICENSE_KEY` | *(unset)* | MaxMind license key for `maxmind_data_update` |
| `MMDB_DIR` | `/data/maxmind` | Directory containing `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` |
| `STATE_DIR` | `/data/state` → `./data` → `/tmp/whoami-startpage-data` | First writable directory for partitioned JSON state; unwritable paths log a warning instead of crashing requests |
| `STATE_ENABLED` | `true` | Enable/disable persistent JSON state writes (set `false` for strict stateless mode) |
| `STATE_RETENTION_DAYS` | `30` | Prune partitioned JSON state files older than N days on startup (`0` disables pruning) |
| `IPINFO_TOKEN` | `""` | Optional IPinfo.io API token (sent via `Authorization: Bearer`) |
| `HLID_SECRET` | *(ephemeral CSPRNG)* | HMAC secret for signing `wsp_uid` cookies (min 16 chars; generate with `openssl rand -base64 32`) |
| `ALLOWED_HOSTS` | `*` | Comma-separated Host header allowlist for `TrustedHostMiddleware` (set to your hostname in production) |
| `TRUSTED_PROXIES` | Loopback + RFC1918 + ULA | Comma-separated proxy CIDRs trusted to supply `CF-Connecting-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` |
| `COOKIE_SECURE` | `auto` | Cookie `Secure` attribute policy (`auto` detects HTTPS / trusted `X-Forwarded-Proto`, or force `true`/`false`) |

---

## Running with Docker Compose

```bash
docker compose up -d
```

On first start, `maxmind_data_update` downloads `GeoLite2-City.mmdb`, `GeoLite2-Country.mmdb`, and `GeoLite2-ASN.mmdb` into the `maxmind_data` volume. The `app` container mounts `maxmind_data` read-only at `/data/maxmind`, persists JSON state to `./data` (`/data/state`), and binds exclusively to `http://127.0.0.1:8000` for your reverse proxy or Cloudflare tunnel.

Follow structured JSON logs:

```bash
docker compose logs -f app
```

### API Quick-Start Examples

```bash
# Liveness check (rate-limit exempt)
curl -s http://127.0.0.1:8000/healthz

# Phase 1 server-observed metadata
curl -s http://127.0.0.1:8000/api/me

# Simulate a request arriving from a trusted proxy (e.g., loopback)
curl -s -H "CF-Connecting-IP: 8.8.8.8" -H "cf-ipcountry: US" http://127.0.0.1:8000/api/me

# IP threat intel lookup (requires IPINFO_TOKEN and a public IP)
curl -s -H "X-Forwarded-For: 8.8.8.8" http://127.0.0.1:8000/api/intel

# Submit client observables payload
curl -s -X POST http://127.0.0.1:8000/api/receive \
  -H "Content-Type: application/json" \
  -d '{"type":"browser_observables","data":{"timezone":"UTC"}}'
```

### Production Reverse Proxy / Cloudflare Tunnel

When exposing `whoami-startpage` behind Cloudflare Tunnel or another reverse proxy:

- Set `ALLOWED_HOSTS` to your exact hostname(s) (e.g. `ALLOWED_HOSTS=whoami.example.com`).
- Restrict `TRUSTED_PROXIES` to the proxy's source IP/CIDR (e.g. `127.0.0.1/32` or the Docker network subnet).
- Set `HLID_SECRET` to a persistent random value (`openssl rand -base64 32`, minimum 16 chars) so `wsp_uid` cookies remain valid across restarts.
- Keep `COOKIE_SECURE=auto` (or set `true` when TLS is guaranteed end-to-end).

---

## Development & Testing

This project uses [`uv`](https://docs.astral.sh/uv/) with isolated virtual environments stored **strictly outside the repository** (`~/.local/venvs/whoami-startpage` and `~/.local/venvs/whoami-startpage-docs`). Never create a local `.venv/`.

```bash
make dev-setup   # fetch & SHA-256 verify ThumbmarkJS + sync dev dependencies
make lint        # ruff check + ruff format --check
make typecheck   # basedpyright (standard mode)
make test         # run pytest unit/integration suite
make test-cov     # run pytest with coverage report (>=85%)
make test-e2e     # run headless Chrome E2E smoke test (Playwright)
make docker-test  # build image and run hardened container smoke test
make docs-build   # build Zensical docs site (--clean --strict)
make run         # start local dev server on 127.0.0.1:8000 with hot-reload
make clean       # remove caches and build artifacts
```

If you use [direnv](https://direnv.net/), `.envrc` sets `UV_PROJECT_ENVIRONMENT`, `UV_CACHE_DIR`, and `UV_LINK_MODE=copy` automatically after `direnv allow`.

---

## Security & License

- **Security:** Report security issues privately via the repository's security advisories or contact `ndejong@psaintelligence.com`.
- **License:** Licensed under the [Apache License 2.0](LICENSE).
