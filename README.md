# whoami-startpage

A lightweight, stateless session health check tool. Open it in your browser before you start browsing and see what the internet sees about you — your IP address, geolocation, ISP, TLS fingerprint, HTTP headers, browser properties, and whether any major platforms detect you as logged in.

Designed to be clean and informative without the drama. Think of it as a medical chart, not a hacker terminal.

Live at [whoami.threatpatrols.com](https://whoami.threatpatrols.com)

---

## What it reports

**Instant (server-side on page load)**
- IP address — resolved from Cloudflare headers when present, falling back to `X-Forwarded-For` or the direct connection
- Country from two independent sources: Cloudflare edge (`cf-ipcountry`) and local MaxMind GeoLite2-City database — discrepancies between the two are themselves a signal
- City and ASN/ISP from MaxMind GeoLite2 databases, updated automatically every 72 hours
- TLS fingerprints: JA3 hash and JA4, injected by Cloudflare when it sits in front of the app
- HTTP request headers: `User-Agent`, `Accept-Language`, `Sec-Fetch-*`

**Async (client-side after load)**
- Browser properties: platform, language, screen resolution, colour depth, CPU core count, connection type, timezone, Do Not Track, cookie status
- Browser fingerprint via [ThumbmarkJS](https://github.com/fingerprintjs/thumbmarkjs): browser, OS, and system attributes hash
- Storage observables: tracks visit counters across cookies, localStorage, sessionStorage, IndexedDB, and Cache API to detect selective clearing behaviors
- IP threat intelligence via [IPinfo.io](https://ipinfo.io): VPN, proxy, Tor, and hosting flag checks
- Login detection via XS-Leak: infers whether you have an active session on Google, Microsoft, Facebook, and Twitter/X using image load timing

All client-side data is `POST`ed to the backend for structured JSON logging only. Nothing is stored in a database.

---

## Architecture

```
Browser
   │
   ├── GET /          → FastAPI renders HTML with Phase 1 data injected
   ├── GET /api/me    → Phase 1 data as JSON
   ├── GET /api/intel → External IP threat lookup (IPinfo.io)
   └── POST /api/log-client → Accepts browser observables, storage counters, and ThumbmarkJS data, logs to stdout
```

Two Docker services:

| Service | Image | Role |
|---|---|---|
| `geoipupdate` | `maxmindinc/geoipupdate` | Downloads and refreshes MaxMind MMDB files into a shared volume |
| `app` | Built from `Dockerfile` | FastAPI application, reads MMDB volume read-only |

If Cloudflare sits in front of the app (tunnel, proxied DNS, or Workers), the `cf-*` headers populate automatically and enrich the output. The app runs correctly without Cloudflare — those fields simply show `—`.

---

## Prerequisites

- Docker and Docker Compose
- A free [MaxMind account](https://www.maxmind.com/en/geolite2/signup) for GeoIP database downloads
- An [IPinfo.io](https://ipinfo.io) token for the IP threat intelligence card (optional — the card shows an error message if not configured)

---

## Configuration

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```ini
# MaxMind GeoLite2 credentials — https://www.maxmind.com/en/geolite2/signup
MAXMIND_ACCOUNT_ID=123456
MAXMIND_LICENSE_KEY=xxxxxxxxxxxxxxxxxxxx

# IPinfo.io token — optional, enables the IP Intel card
IPINFO_TOKEN=xxxxxxxxxxxxxxxxxxxx
```

---

## Running in production

```bash
docker compose up -d
```

Note: The `geoipupdate` service is commented out by default in `docker-compose.yml`. Uncomment it to enable automatic MaxMind database updates.

On first start the `geoipupdate` container downloads `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` into a named Docker volume. The `app` container mounts that volume read-only. Databases are refreshed automatically every 72 hours — MaxMind publishes updates twice a week.

The app listens on `http://localhost:8000`. Put your reverse proxy or Cloudflare tunnel in front of it as needed.

To follow logs:

```bash
docker compose logs -f app
```

Logs are structured JSON, one object per line:

```json
{"timestamp": "2026-04-12T10:00:00Z", "level": "INFO", "message": "page_load", "client_ip": "1.2.3.4", "ja3_hash": "abc123", "ja4": "t13d..."}
```

---

## Running in development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management. The virtual environment is stored **outside the project root** to keep the working directory clean.

### Virtual environment location

`.envrc` sets `UV_PROJECT_ENVIRONMENT` so uv never creates a `.venv` inside the project:

```
UV_PROJECT_ENVIRONMENT=~/.local/venvs/whoami-startpage
```

If you use [direnv](https://direnv.net/), allow the file once and it is handled automatically for every subsequent command:

```bash
direnv allow
```

Without direnv, export the variable manually before running any `uv` command:

```bash
export UV_PROJECT_ENVIRONMENT=~/.local/venvs/whoami-startpage
```

### Install dependencies

```bash
make sync
```

This creates (or updates) the virtual environment at `~/.local/venvs/whoami-startpage` and installs all dependencies from `uv.lock`.

### GeoIP databases

For GeoIP to work locally you need the MMDB files on disk. The quickest way is to run just the `geoipupdate` container and point the app at its volume:

```bash
# Start only the geoipupdate container
docker compose up -d geoipupdate

# Find the volume mount path
docker volume inspect wsp_geoip_data --format '{{ .Mountpoint }}'
```

### Run the app

```bash
export MMDB_DIR=$(docker volume inspect wsp_geoip_data --format '{{ .Mountpoint }}')
export IPINFO_TOKEN=your_token_here   # optional

uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The app is then available at `http://localhost:8000`. Hot-reload is active — changes to `app/` take effect immediately.

If you do not have MaxMind credentials, the GeoIP rows will display `—` and the app remains fully functional otherwise.

---

## Project layout

```
whoami-startpage/
├── app/
│   ├── main.py          # FastAPI application — routes, GeoIP lookups, logging
│   ├── lib/             # Supporting modules (config, geoip, logger, rate_limit, security)
│   ├── routes/          # API route handlers
│   ├── templates/       # Jinja2 templates for components and main page
│   │   ├── index.html   # Main page template
│   │   └── component-*.html # Individual component templates
│   └── static/          # Static assets (CSS, JS, images)
│       ├── css/         # Stylesheets
│       ├── img/         # SVG icons for login detection
│       └── js/          # JavaScript files for client-side functionality
│           ├── utils.js             # Shared DOM helpers
│           ├── browser-observables.js # Navigator/screen properties collection
│           ├── ipinfo-intel.js      # IP threat intelligence fetching
│           ├── login-detection.js   # XS-Leak login detection
│           ├── storage-observables.js # Storage mechanism tracking
│           ├── thumbmark.umd.js     # ThumbmarkJS library (UMD build)
│           └── thumbmark-init.js    # ThumbmarkJS initialization and fingerprinting
├── .env.example          # Environment variable template
├── .envrc               # Sets UV_PROJECT_ENVIRONMENT — venv lives at ~/.local/venvs/whoami-startpage
├── .gitignore
├── docker-compose.yml    # Production service definitions
├── Dockerfile            # Python 3.13 slim + uv
├── pyproject.toml        # Project metadata and dependencies
└── uv.lock              # Pinned dependency lockfile
```

---

## Cloudflare integration

The app reads the following Cloudflare headers when present:

| Header | Used for |
|---|---|
| `CF-Connecting-IP` | True client IP (bypasses proxies) |
| `cf-ipcountry` | Country code from Cloudflare edge |
| `cf-ja3-hash` | JA3 TLS fingerprint |
| `cf-ja4` | JA4 TLS fingerprint |
| `CF-Ray` | Request trace ID |

None of these are required. When absent, the app falls back gracefully — IP from `X-Forwarded-For` or the direct connection, country from GeoLite2 only, fingerprint fields blank.
