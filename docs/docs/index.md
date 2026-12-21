# Whoami Startpage

[![Checks](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/checks.yml)
[![Docs](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/psaintelligence/whoami-startpage/actions/workflows/docs.yml)
![Python](https://img.shields.io/badge/python-%3E%3D3.13-blue)
[![License](https://img.shields.io/badge/license-Apache--2.0-green.svg)](https://github.com/psaintelligence/whoami-startpage/blob/main/LICENSE)

Authored and maintained by **[PSA Intelligence Pte Ltd](https://www.psaintelligence.com)**.

!!! note "Early Development"
    `whoami-startpage` is in active early development (pre-1.0); breaking changes may occur between minor releases.

A lightweight session health check tool. Open it in your browser before you start browsing and see what the internet sees about you — your IP address, geolocation, ISP, TLS fingerprint, HTTP headers, browser properties, storage counters, and whether any major platforms detect you as logged in.

Designed to be clean and informative without the drama — a medical chart, not a hacker terminal.

## What It Reports

### Instant (Server-Side on Page Load)

- **IP address** — resolved from trusted reverse-proxy headers (`CF-Connecting-IP`, then rightmost-untrusted `X-Forwarded-For`) when the direct peer matches `TRUSTED_PROXIES`, falling back to the direct connection IP.
- **Country (dual-source)** — Cloudflare edge (`cf-ipcountry`) and local MaxMind GeoLite2-City database; discrepancies are surfaced as a signal.
- **City and ASN/ISP** — from local MaxMind GeoLite2 databases, refreshed automatically every 72 hours and reloaded on file updates.
- **TLS fingerprints** — JA3 hash and JA4 injected by Cloudflare when sitting in front of the app.
- **HTTP request headers** — `User-Agent`, `Accept-Language`, `Accept`, `Accept-Encoding`, `Referer`, and `Sec-Fetch-*`.

### Async (Client-Side After Load)

- **Browser properties** — User-Agent Client Hints, platform, language, screen resolution, colour depth, CPU cores, device memory, connection type, timezone, Do Not Track, and cookie status.
- **Privacy & bot signals** — viewport and window geometry, touch points, PDF viewer, WebDriver flag, Global Privacy Control, media devices, and Permissions API states.
- **Browser fingerprint** — [ThumbmarkJS](https://github.com/thumbmarkjs/thumbmarkjs) browser, OS, and system attributes hash.
- **Storage observables** — visit counters across cookies, `localStorage`, `sessionStorage`, IndexedDB, Cache API, and favicon ETag cache revalidation to spot selective clearing.
- **IP threat intelligence** — VPN, proxy, Tor, hosting flags, and org info via [IPinfo.io](https://ipinfo.io) (public IPs only, Bearer token auth).
- **Leak & opsec checks** — WebRTC local LAN IP exposure, WebGL GPU/renderer string, Canvas/Audio/Font fingerprint surfaces, Storage Quota, UA vs. Client Hints/ThumbmarkJS consistency, and Timezone vs. IP GeoIP longitude consistency.
- **XS-Leak exposures** — probes 7 live cross-site image-redirect endpoints (Microsoft, Amazon, Reddit, Instagram, Pinterest, Spotify, and Telegram) via `app/lib/xsleak_targets.py`. Protected or logged-out browsers report **No Leak**; dead/4xx/CORP-blocked/SameSite-immune targets were pruned.

Client-side observables are `POST`ed to `POST /api/receive`, emitted as structured JSON logs to stdout, and stored as bounded, partitioned JSON state files under `STATE_DIR` (tied to signed `wsp_uid` HLID cookies, validated IPs, and ThumbmarkJS hashes).
