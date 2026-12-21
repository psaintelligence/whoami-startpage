# PSA Intelligence Whoami Startpage

[![Checks](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml)
[![Docs](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml)
![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue)
[![License](https://img.shields.io/github/license/psaintelligence/whoami-startpage.svg)](https://github.com/psaintelligence/whoami-startpage/blob/main/LICENSE)

Maintained by **[PSA Intelligence](https://github.com/psaintelligence)** — *Pre-Alpha (early active development)*.

A lightweight session health check tool. Open it in your browser before you start browsing and see what the internet sees about you — your IP address, geolocation, ISP, TLS fingerprint, HTTP headers, browser properties, storage counters, and whether any major platforms detect you as logged in.

Designed to be clean and informative without the drama. Think of it as a medical chart, not a hacker terminal.

Documentation is built locally via `make docs-build` while pre-alpha (GitHub Pages deployment will be enabled at release).

---

## What it reports

**Instant (server-side on page load)**
- **IP address** — resolved from trusted reverse-proxy headers (`CF-Connecting-IP`, then `X-Forwarded-For`) when the direct peer is in `TRUSTED_PROXIES`, falling back to the direct connection IP.
- **Country (dual-source)** — Cloudflare edge (`cf-ipcountry`) and local MaxMind GeoLite2-City database; discrepancies between the two are surfaced as a signal.
- **City and ASN/ISP** — from local MaxMind GeoLite2 databases (`GeoLite2-City.mmdb`, `GeoLite2-ASN.mmdb`), refreshed automatically every 72 hours and hot-reloaded on update.
- **TLS fingerprints** — JA3 hash and JA4 injected by Cloudflare when it sits in front of the app.
- **HTTP request headers** — `User-Agent`, `Accept-Language`, `Accept`, `Accept-Encoding`, `Referer`, and `Sec-Fetch-*`.

**Async (client-side after load)**
- **Browser properties** — User-Agent Client Hints, platform, language, screen resolution, colour depth, CPU core count, device memory, connection type, timezone, Do Not Track, and cookie status.
- **Privacy & bot signals** — viewport/outer window dimensions, touch points, PDF viewer, WebDriver detection, Global Privacy Control, media devices, and Permissions API states.
- **Browser fingerprint** — [ThumbmarkJS](https://github.com/thumbmarkjs/thumbmarkjs) browser, OS, and system attributes hash (vendored and SHA-256 verified).
- **Storage observables** — tracks independent visit counters across cookies, `localStorage`, `sessionStorage`, IndexedDB, Cache API, and favicon ETag cache revalidation to detect selective clearing behaviors.
- **IP threat intelligence** — VPN, proxy, Tor, hosting flags, and org lookup via [IPinfo.io](https://ipinfo.io) (optional `IPINFO_TOKEN`, 24h cache, public IPs only).
- **Login detection (XS-Leak)** — infers active sessions across 16 platforms (Google, Microsoft, Facebook, Twitter/X, Telegram, Slack, Zoom, GitHub, Amazon, Reddit, Dropbox, LinkedIn, Instagram, Pinterest, Spotify, and PayPal) using auth-gated image-redirect `onload`/`onerror` probing.

### State Persistence & Logging

Client-side observables are `POST`ed to `POST /api/receive`, emitted as structured JSON logs to stdout, and persisted as partitioned JSON files under `STATE_DIR`:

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
   ├── GET /favicon.ico   → ETag-validated favicon for cache-persistence detection
   ├── GET /api/me        → Phase 1 data as JSON
   ├── GET /api/intel     → External IP threat lookup (IPinfo.io, Bearer auth, 24h cache)
   └── POST /api/receive  → Logs client observables (JSON stdout) & persists bounded JSON state under STATE_DIR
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
| `STATE_DIR` | `/data` (or `./data` locally) | Directory for partitioned JSON visit/fingerprint state (`./data` mounted to `/data/state` in Compose) |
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

---

## Development & Testing

This project uses [`uv`](https://docs.astral.sh/uv/) with isolated virtual environments stored **strictly outside the repository** (`~/.local/venvs/whoami-startpage` and `~/.local/venvs/whoami-startpage-docs`). Never create a local `.venv/`.

```bash
make dev-setup   # fetch & SHA-256 verify ThumbmarkJS + sync dev dependencies
make lint        # ruff check + ruff format --check
make typecheck   # basedpyright (standard mode)
make test        # run pytest suite
make docs-build  # build Zensical docs site (--clean --strict)
make run         # start local dev server on 127.0.0.1:8000 with hot-reload
make clean       # remove caches and build artifacts
```

If you use [direnv](https://direnv.net/), `.envrc` sets `UV_PROJECT_ENVIRONMENT`, `UV_CACHE_DIR`, and `UV_LINK_MODE=copy` automatically after `direnv allow`.

---

## Security & License

- **Security:** Report security issues privately via the repository's security advisories or contact `ndejong@psaintelligence.com`.
- **License:** Licensed under the [Apache License 2.0](LICENSE).
