# Architecture

`whoami-startpage` is a stateless FastAPI application designed to run alongside an optional MaxMind `geoipupdate` container behind a reverse proxy or Cloudflare tunnel.

## Request Flow

```mermaid
flowchart LR
    B[Browser] -->|"GET /"| A[FastAPI App]
    B -->|"GET /api/me"| A
    B -->|"GET /api/intel"| A
    B -->|"POST /api/log-client"| A
    A -->|read-only| M[(GeoLite2 MMDB)]
    A -->|optional lookup| I[IPinfo.io]
    A -->|structured JSON| L[stdout logs]
```

## Docker Services

| Service | Image | Role |
| --- | --- | --- |
| `geoipupdate` | `maxmindinc/geoipupdate` | Downloads and refreshes MaxMind MMDB files into a shared volume |
| `app` | Built from `Dockerfile` | FastAPI application; reads the MMDB volume read-only |

## Cloudflare Integration

When Cloudflare sits in front of the app (tunnel, proxied DNS, or Workers), the following headers enrich the output automatically:

| Header | Used for |
| --- | --- |
| `CF-Connecting-IP` | True client IP (bypasses proxies) |
| `cf-ipcountry` | Country code from Cloudflare edge |
| `cf-ja3-hash` | JA3 TLS fingerprint |
| `cf-ja4` | JA4 TLS fingerprint |
| `CF-Ray` | Request trace ID |

None of these headers are required; when absent, the app falls back gracefully.
