# whoami-startpage

!!! warning "Pre-Alpha"
    `whoami-startpage` is currently in early active development (pre-alpha) and has not been released yet.

A lightweight, stateless session health check tool. Open it in your browser before you start browsing and see what the internet sees about you — your IP address, geolocation, ISP, TLS fingerprint, HTTP headers, browser properties, and whether any major platforms detect you as logged in.

Designed to be clean and informative without the drama — a medical chart, not a hacker terminal.

## What It Reports

### Instant (Server-Side on Page Load)

- **IP address** — resolved from Cloudflare headers when present, falling back to `X-Forwarded-For` or the direct connection.
- **Country (dual-source)** — Cloudflare edge (`cf-ipcountry`) and local MaxMind GeoLite2-City database; discrepancies are surfaced as a signal.
- **City and ASN/ISP** — from MaxMind GeoLite2 databases, updated automatically every 72 hours.
- **TLS fingerprints** — JA3 hash and JA4 injected by Cloudflare when sitting in front of the app.
- **HTTP request headers** — `User-Agent`, `Accept-Language`, and `Sec-Fetch-*`.

### Async (Client-Side After Load)

- **Browser properties** — platform, language, screen resolution, colour depth, CPU cores, connection type, timezone, Do Not Track, and cookie status.
- **Browser fingerprint** — ThumbmarkJS browser, OS, and system attributes hash.
- **Storage observables** — visit counters across cookies, `localStorage`, `sessionStorage`, IndexedDB, and Cache API to spot selective clearing.
- **IP threat intelligence** — VPN, proxy, Tor, and hosting flags via [IPinfo.io](https://ipinfo.io).
- **Login detection (XS-Leak)** — infers active sessions on Google, Microsoft, Facebook, and Twitter/X using image load timing.

All client-side data is `POST`ed to the backend for structured JSON logging only. Nothing is stored in a database.
