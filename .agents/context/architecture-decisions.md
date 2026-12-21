# Architecture Decisions

Decisions made about the `whoami-startpage` codebase, with context and rationale.
Format: lightweight ADR — Status / Context / Decision / Consequences.

---

## ADR-1: Python 3.13 + modern type annotations

**Status:** Accepted

**Context:** The project is greenfield. We want to use current Python idioms and avoid accumulating legacy typing syntax.

**Decision:**
- Target Python 3.13 (`requires-python = ">=3.13"`, `.python-version` pinned to `3.13`).
- Use native generics (`list[X]`, `dict[K, V]`) and native unions (`X | None`).
- Prohibit `Optional`, `Union`, `List`, `Dict`, and `from __future__ import annotations`.
- Enforce via Ruff `UP` rules on `target-version = "py313"`.

**Consequences:** Code is shorter and uses current Python. Agents must not introduce older typing forms. Tests/lint catch violations.

---

## ADR-2: No local `.venv` in the repository

**Status:** Accepted

**Context:** A repository-local `.venv` can be accidentally committed, breaks reproducibility across environments, and pollutes `git status`.

**Decision:**
- Virtual environment lives at `${HOME}/.local/venvs/whoami-startpage`.
- uv cache lives at `/tmp/.uv-cache-whoami-startpage`.
- `UV_LINK_MODE=copy` avoids symlinks that break across mount/network file systems.
- All uv invocations go through `scripts/uv-exec`, which exports these variables.

**Consequences:** Clean working tree, consistent environment across agents and CI. Requires wrapper discipline.

---

## ADR-3: Lightweight JSON state — no relational database

**Status:** Accepted

**Context:** The tool needs lightweight visit/fingerprint correlation and startup disk-health trends without running a relational database server.

**Decision:**
- No relational database server.
- Persist bounded, partitioned, atomically written JSON files under `STATE_DIR` (cookie visits/fingerprints tied to HMAC-signed `wsp_uid` HLID cookies, validated IP visits, ThumbmarkJS hash mappings, and startup disk/inode health history).
- Keep ephemeral in-memory caches for expensive lookups (e.g., 24h IPinfo cache, 24h SVG icon cache).

**Consequences:** Simple ops and no database dependency; requires careful per-file locking, path-traversal guards, and disk/inode monitoring (single-process only).

---

## ADR-4: Synchronous Phase 1, asynchronous Phase 3

**Status:** Accepted

**Context:** The landing page must feel instant. GeoIP and request parsing are fast enough to do synchronously; external IP intel is slow and unreliable.

**Decision:**
- `extract_phase1()` and template rendering run synchronously on `GET /`.
- GeoIP uses a synchronous MaxMind reader from local `.mmdb` files.
- `/api/intel` (ipinfo.io) is async and cached for 24 hours.
- Login detection is entirely client-side (image-redirect) so the server is uninvolved.

**Consequences:** Fast TTFB. External latency is isolated to API calls that the UI expects to be slow.

---

## ADR-5: Local MaxMind MMDB for GeoIP

**Status:** Accepted

**Context:** We need city/country/ASN without relying on a paid or rate-limited SaaS for every request.

**Decision:**
- Ship/use local `GeoLite2-City.mmdb` and `GeoLite2-ASN.mmdb` files.
- `MMDB_DIR` env var points to the directory containing the `.mmdb` files.
- Docker Compose mounts a persistent volume for the MMDB data.

**Consequences:** Fast, private, no API key needed for GeoIP. Requires periodic MMDB updates out-of-band.

---

## ADR-6: Optional ipinfo.io for threat/proxy intel

**Status:** Accepted

**Context:** We want VPN/Tor/proxy/proxy insight when available, but the tool must still work without it.

**Decision:**
- `/api/intel` calls ipinfo.io using `IPINFO_TOKEN`.
- If the token is missing, the endpoint returns an informative error field and the UI degrades gracefully.
- Results are cached in memory for 24 hours (`cachetools.TTLCache`).

**Consequences:** Works without config; richer data when token is present. Cache reduces token usage and latency.

---

## ADR-7: Vanilla JS/CSS frontend — no SPA framework

**Status:** Accepted

**Context:** The page is informational and static. A framework would add bundle size, build steps, and dependencies for no benefit.

**Decision:**
- Use vanilla JavaScript and hand-written CSS.
- Third-party fingerprinting (ThumbmarkJS) is vendored via `scripts/fetch-vendor.sh`.
- Components are rendered server-side with Jinja2 includes (`component-*.html`).

**Consequences:** Minimal JS payload, no build pipeline, easy to audit. Slightly more DOM manipulation code than a reactive framework would require.

---

## ADR-8: Client-side login detection via image-redirect (XS-Leak)

**Status:** Accepted

**Context:** We want to infer logged-in status for popular platforms without credentials. Timing-based probes are unreliable and produce false positives.

**Decision:**
- Load `<img>` tags whose `src` is an auth-gated URL with a redirect/continue parameter pointing to a favicon.
- Logged-in users get HTTP 302 to the image → `onload`.
- Logged-out users get an HTML login page or 404 → `onerror`.
- No timing thresholds. No server-side fetch with credentials.

**Consequences:** Simpler, more reliable signal than timing. Requires careful CSP `img-src` entries that include bare domains (wildcards do not match top-level `domain.com`).

---

## ADR-9: Intentionally lenient security headers for demo purposes

**Status:** Accepted

**Context:** The tool *demonstrates* browser fingerprinting, referrer leakage, clickjacking/XS-Leak behavior. Locking everything down would defeat the purpose.

**Decision:**
- Send `X-Content-Type-Options: nosniff` and `X-Robots-Tag: noindex,...`.
- Do **not** send `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Strict-Transport-Security`.
- CSP allows external image loads from the exact domains used by login probes, but keeps `default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `connect-src 'self'`, `base-uri 'self'`, `form-action 'self'`.

**Consequences:** The page can be framed, can leak referrers, and can load cross-origin images for the demo. Basic protection against mixed content and arbitrary script injection remains.

---

## ADR-10: Rate limiting via slowapi

**Status:** Accepted

**Context:** Public endpoints that accept data or call external APIs need basic abuse protection without adding heavy infrastructure.

**Decision:**
- Use `slowapi` with `limits` backend.
- Three tiers: `PAGE` (light), `API_LIGHT` (moderate), `API_HEAVY` (strict).
- Limits apply to `/api/me`, `/api/intel`, `/api/receive`, and `GET /`. (`GET /healthz` is intentionally rate-limit-exempt for container healthchecks.)

**Consequences:** Simple in-process rate limiting. Not distributed across multiple server instances.

---

## ADR-11: Structured JSON logging to stdout

**Status:** Accepted

**Context:** Logs need to be parseable by log aggregators and should include request context (IP, fingerprints).

**Decision:**
- Use `python-json-logger` for all logs.
- Logs include `timestamp`, `level`, `client_ip`, `ja3_hash`, and the JSON payload/message.
- `/api/receive` emits client payloads to stdout as structured JSON logs and persists bounded JSON state under `STATE_DIR`.

**Consequences:** Compatible with container log shippers. No persistence layer needed.

---

## ADR-12: External Cloudflare Tunnel / reverse proxy for public access

**Status:** Accepted

**Context:** The project is designed to be exposed to the public internet for demonstration. We want TLS + tunnel without managing TLS termination inside the app container.

**Decision:**
- Deploy an external `cloudflared` tunnel or reverse proxy in front of the `app` service (not bundled in `docker-compose.yml`).
- The app container binds to `127.0.0.1:8000` and does not terminate TLS directly.
- Cloudflare Managed Transform headers (`CF-Connecting-IP`, `cf-ja3-hash`, `cf-ja4`, `cf-ray`, `cf-ipcountry`) are honored only when the direct TCP peer matches `TRUSTED_PROXIES`.

**Consequences:** Easy public HTTPS endpoint. Local dev runs on plain HTTP at `127.0.0.1:8000`.
