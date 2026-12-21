# Architecture

`whoami-startpage` is a FastAPI application designed to run alongside a MaxMind `maxmind_data_update` container behind a reverse proxy or Cloudflare tunnel.

## Request Flow

```mermaid
flowchart LR
    B[Browser] -->|"GET /"| A[FastAPI App]
    B -->|"GET /favicon.ico"| A
    B -->|"GET /healthz"| A
    B -->|"GET /api/probe/etag"| A
    B -->|"GET /api/me"| A
    B -->|"GET /api/intel"| A
    B -->|"POST /api/receive"| A
    A -->|read-only + hot-reload| M[(GeoLite2 MMDB)]
    A -->|optional Bearer lookup| I[IPinfo.io]
    A -->|partitioned JSON| S[(STATE_DIR)]
    A -->|structured JSON| L[stdout logs]
```

## State Persistence

Rather than a relational database, `whoami-startpage` persists bounded, atomically written JSON files under `STATE_DIR`:

- `cookie/<YYYY>/<MM>/<DD>/<hlid>/visits.json` (last 1,000 visit timestamps) and `fingerprints.json` (last 20 client observable payloads) for each HMAC-signed `wsp_uid` HLID cookie.
- `ip/ipv4/...` and `ip/ipv6/...` (last 1,000 visits per validated IP address).
- `thumbprintjs/<aa>/<bb>/<hash>-visits.json` (last 1,000 hash-to-cookie mappings).
- `app_state.json` (startup disk and inode utilization trend records).

## Docker Services

| Service | Image | Role |
| --- | --- | --- |
| `app` | Built from `Dockerfile` | FastAPI application (`127.0.0.1:8000`); reads `maxmind_data` read-only at `/data/maxmind` and persists JSON state at `/data/state` (`./data`) |
| `maxmind_data_update` | `maxmindinc/geoipupdate` (digest-pinned) | Downloads and refreshes MaxMind MMDB files every 72 hours into the `maxmind_data` volume |

## Cloudflare & Proxy Integration

Forwarding headers (`CF-Connecting-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`) are honored only when the direct TCP peer matches a CIDR in `TRUSTED_PROXIES`.

| Header | Used for |
| --- | --- |
| `CF-Connecting-IP` | Client IP (when received from a trusted proxy) |
| `cf-ipcountry` | Country code from Cloudflare edge |
| `cf-ja3-hash` | JA3 TLS fingerprint |
| `cf-ja4` | JA4 TLS fingerprint |
| `CF-Ray` | Request trace ID |

None of these headers are required; when absent, the app falls back gracefully.
