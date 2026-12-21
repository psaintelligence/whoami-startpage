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

- `MMDB_DIR` (default `/data/maxmind`): directory containing `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb`.
- `STATE_DIR` (default: first writable of `/data/state`, `./data`, or `/tmp/whoami-startpage-data`): directory for partitioned JSON persistence. Unwritable paths log a warning and degrade gracefully instead of returning HTTP 500.
- `STATE_ENABLED` (default `true`): set `false` for strict zero-persistence stateless mode.
- `STATE_RETENTION_DAYS` (default `30`): deletes partitioned JSON files older than N days on startup (`0` disables pruning; `app_state.json` is never pruned).

## Running with Docker Compose

```bash
docker compose up -d
```

`maxmind_data_update` downloads `GeoLite2-City.mmdb`, `GeoLite2-Country.mmdb`, and `GeoLite2-ASN.mmdb` into the `maxmind_data` volume and refreshes them every 72 hours. The `app` container automatically detects updated MMDB files and reloads its readers.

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
