# Configuration

## Prerequisites

- Docker and Docker Compose.
- A free [MaxMind account](https://www.maxmind.com/en/geolite2/signup) for GeoIP database downloads.
- An optional [IPinfo.io](https://ipinfo.io) token for the IP threat intelligence card.

## Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```ini
# MaxMind GeoLite2 credentials — https://www.maxmind.com/en/geolite2/signup
MAXMIND_ACCOUNT_ID=123456
MAXMIND_LICENSE_KEY=xxxxxxxxxxxxxxxxxxxx

# IPinfo.io token — optional, enables the IP Intel card (sent via Authorization: Bearer)
IPINFO_TOKEN=xxxxxxxxxxxxxxxxxxxx

# HMAC secret for signing wsp_uid HLID cookies (min 16 chars; generate with: openssl rand -base64 32)
HLID_SECRET=replace_with_a_strong_random_secret

# Comma-separated Host header allowlist for TrustedHostMiddleware (set to your hostname in production)
ALLOWED_HOSTS=*

# Comma-separated trusted proxy CIDRs allowed to set CF-Connecting-IP / X-Forwarded-For / X-Forwarded-Proto
TRUSTED_PROXIES=127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7

# Cookie Secure flag policy: auto (default), true, or false
COOKIE_SECURE=auto
```

Additional runtime paths (pre-configured in `docker-compose.yml`):

- `MMDB_DIR` (default `/data/maxmind`): read-only directory containing `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb`. This is separate from `STATE_DIR`; `app` only reads and hot-reloads `.mmdb` files from `MMDB_DIR` and does **not** download them itself.
- `STATE_DIR` (default: first writable of `/data/state`, `./data`, or `/tmp/whoami-startpage-data`): directory for partitioned JSON persistence. The container runs as non-root `appuser` (**UID `1000`, GID `1000`**), so mounted state directories must be writable by `1000:1000`. Unwritable paths log a warning (`state_write_failed`) and degrade gracefully instead of returning HTTP 500.
- `STATE_ENABLED` (default `true`): set `false` for strict zero-persistence stateless mode.
- `STATE_RETENTION_DAYS` (default `30`): deletes partitioned JSON files older than N days on startup (`0` disables pruning; `app_state.json` is never pruned).

## Full Setup with Docker Compose

A complete deployment runs **two services** sharing a Docker named volume (`maxmind_data`):

1. **`app`** (`ghcr.io/psaintelligence/whoami-startpage`) — serves the web UI and API, writes JSON state to `STATE_DIR` (`/data/state`), and mounts `maxmind_data` **read-only** at `MMDB_DIR` (`/data/maxmind`). It does **not** read `MAXMIND_ACCOUNT_ID` / `MAXMIND_LICENSE_KEY` or download MaxMind databases itself.
2. **`maxmind_data_update`** (`maxmindinc/geoipupdate`) — uses `MAXMIND_ACCOUNT_ID` and `MAXMIND_LICENSE_KEY` to download `GeoLite2-City.mmdb`, `GeoLite2-Country.mmdb`, and `GeoLite2-ASN.mmdb` into the `maxmind_data` volume and refreshes them every 72 hours. The `app` container automatically detects updated `.mmdb` files and reloads its readers.

### Example `docker-compose.yml`

Save this alongside your `.env` file (or use the repository's `docker-compose.yml` to build locally):

```yaml
volumes:
  maxmind_data:

services:
  app:
    image: ghcr.io/psaintelligence/whoami-startpage:latest
    restart: unless-stopped
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    environment:
      - MMDB_DIR=/data/maxmind
      - STATE_DIR=/data/state
      - STATE_ENABLED=${STATE_ENABLED:-true}
      - STATE_RETENTION_DAYS=${STATE_RETENTION_DAYS:-30}
      - IPINFO_TOKEN=${IPINFO_TOKEN:-}
      - HLID_SECRET=${HLID_SECRET:-}
      - ALLOWED_HOSTS=${ALLOWED_HOSTS:-*}
      - TRUSTED_PROXIES=${TRUSTED_PROXIES:-127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7}
      - COOKIE_SECURE=${COOKIE_SECURE:-auto}
    volumes:
      - maxmind_data:/data/maxmind:ro
      - ./data:/data/state  # host dir must be writable by UID:GID 1000:1000 (appuser)
    ports:
      - "127.0.0.1:8000:8000"

  maxmind_data_update:
    image: maxmindinc/geoipupdate:v8.0.0
    restart: unless-stopped
    environment:
      - GEOIPUPDATE_ACCOUNT_ID=${MAXMIND_ACCOUNT_ID}
      - GEOIPUPDATE_LICENSE_KEY=${MAXMIND_LICENSE_KEY}
      - GEOIPUPDATE_EDITION_IDS=GeoLite2-City GeoLite2-Country GeoLite2-ASN
      - GEOIPUPDATE_FREQUENCY=72
      - GEOIPUPDATE_DB_DIR=/data
    volumes:
      - maxmind_data:/data
```

Start the stack:

```bash
mkdir -p ./data && chown 1000:1000 ./data
docker compose up -d
```

### MaxMind Database Storage & Verification

Because `maxmind_data` is a Docker named volume mounted at `/data` in `maxmind_data_update` and `/data/maxmind:ro` in `app`, `.mmdb` files will **not** appear in `./data` (`STATE_DIR`). Verify the downloads and inspect the mounted volume with:

```bash
docker compose logs maxmind_data_update
docker compose exec app ls -la /data/maxmind
```

If you run `app` **standalone** (without `maxmind_data_update`), passing `MAXMIND_ACCOUNT_ID` / `MAXMIND_LICENSE_KEY` to `app` has no effect — either mount your own `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` into `/data/maxmind:ro`, or omit them and let City/ASN/ISP fields degrade gracefully to `—`.

### State Directory Permissions (`STATE_DIR`)

The `app` container runs as non-root user **`appuser` (UID `1000`, GID `1000`)** with `/app` owned by `root:root` (read-only to `appuser`) and `/data/state` pre-owned by `1000:1000` inside the image:

- **Host bind mount (`./data:/data/state`):** Pre-create and chown the host directory to `1000:1000` (`mkdir -p ./data && chown 1000:1000 ./data`). If Docker auto-creates a missing bind-mount directory on the host, it creates it as `root:root`, which `appuser` cannot write to.
- **Docker named volume (`state_data:/data/state`):** Docker initializes empty named volumes with the image's `/data/state` ownership (`1000:1000`) automatically — no `chown` required.
- **Custom host UID/GID:** Set `user: "<uid>:<gid>"` in `docker-compose.yml` (or `docker run --user <uid>:<gid>`) to match the owner of your host bind-mount directory.
- **No persistent volume / strict stateless mode:** If `/data/state` is not mounted or is on a read-only filesystem, `STATE_DIR` automatically falls back to `/tmp/whoami-startpage-data` (ephemeral across restarts). To disable state writes entirely, set `STATE_ENABLED=false`.

The app binds to `http://127.0.0.1:8000` and emits structured JSON logs to stdout:

```bash
docker compose logs -f app
```

## API Quick-Start Examples

```bash
# Liveness probe (rate-limit exempt)
curl -s http://127.0.0.1:8000/healthz

# Phase 1 observables JSON
curl -s http://127.0.0.1:8000/api/me

# IP threat intel lookup (requires IPINFO_TOKEN and a public IP)
curl -s -H "X-Forwarded-For: 8.8.8.8" http://127.0.0.1:8000/api/intel

# Submit client observables payload
curl -s -X POST http://127.0.0.1:8000/api/receive \
  -H "Content-Type: application/json" \
  -d '{"type":"browser_observables","data":{"timezone":"UTC"}}'
```

## Production Reverse Proxy / Cloudflare Tunnel

- Set `ALLOWED_HOSTS` to your exact hostname(s) (e.g. `whoami.example.com`).
- Narrow `TRUSTED_PROXIES` to the reverse proxy's source IP/CIDR.
- Set `HLID_SECRET` to a persistent random secret (`openssl rand -base64 32`, minimum 16 chars) so `wsp_uid` cookies survive restarts.
- Leave `COOKIE_SECURE=auto` (or force `true` behind HTTPS-only ingress).
