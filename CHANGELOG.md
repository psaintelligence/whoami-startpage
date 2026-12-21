# Changelog

All notable changes to `whoami-startpage` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.4] - 2026-12-21

### Fixed
- Resilient default `STATE_DIR` resolution (`/data/state` → `./data` → `/tmp/whoami-startpage-data`, checking `ST_RDONLY` mounts) so bare `--read-only --tmpfs /tmp` containers work with zero volume mounts.
- High-level async state writers (`add_visit`, `add_fingerprint_data`, `add_ip_visit`, `add_thumbmark_visit`) now log `state_write_failed` on `OSError` instead of returning HTTP 500.
- Fixed `docker/test.sh` to pass `-i` to `docker exec` so smoke assertions actually execute, and added a bare read-only (`/tmp` fallback) container test case.

## [0.2.3] - 2026-12-21

### Changed
- Added GitHub Release job on `v*` tags in `docker-build.yml` and bumped shared workflow callers (`docker-build.yml`, `docs.yml`) to `v1.3.0`.

## [0.2.2] - 2026-12-21

### Fixed
- Parse `scripts/vendor.env` via `sed` in `scripts/fetch-vendor.sh` instead of `source` so ShellCheck passes without `-x` (`SC1091`) in `container-publish.yml`.

## [0.2.1] - 2026-12-21

### Changed
- Bumped `hlid` to `>=0.2.4` (constant-time `hmac.compare_digest`, removes legacy `typing==3.10.0.0` transitive dependency; temporary `exclude-newer-package` exception safe to drop after `2027-01-03`).

### Fixed
- Added `# pyright: ignore[reportMissingImports]` on the two lazy `playwright.sync_api` imports in `tests/test_e2e.py` so `basedpyright` passes cleanly under `--group dev` without requiring the optional `e2e` group in CI.

## [0.2.0] - 2026-12-21

### Added
- **Session Summary card** replacing `.card--placeholder`, aggregating location consistency, IP intel flags, automation detection, storage discrepancies, opsec leak checks, and XS-Leak exposure counts with a one-click **Copy** button for the JSON report.
- **Privacy-hardened footer** linking to `PSA Intelligence Pte Ltd` and the GitHub repository with `rel="noopener noreferrer nofollow external"` and `referrerpolicy="no-referrer"`.
- **Batched Phase 2 telemetry** via lightweight `window.WSP` state bus in `utils.js` and `type: "batch"` support in `POST /api/receive`, with IP-visit write deduplication.
- **Leak & Opsec Checks card** (`component-leak-checks.html`, `leak-checks.js`): offline-deterministic checks for WebRTC LAN IP exposure, WebGL renderer string, Canvas/Audio/Font surfaces, Storage Quota, UA consistency, and Timezone vs. IP GeoIP longitude consistency.
- **Single-source XS-Leak target registry** (`app/lib/xsleak_targets.py`) driving HTML rendering, JS probes, CSP `img-src` (including `https://*.pinterest.com`), and `scripts/update-favicons.py`.
- **Dedicated ETag cache probe** (`GET /api/probe/etag`) decoupled from automatic `/favicon.ico` caching.
- **State lifecycle controls:** `STATE_ENABLED`, `STATE_RETENTION_DAYS` startup TTL pruning (`prune_old_state()`), and cross-process 64-bucket `fcntl.flock` serialization in `app/lib/state.py`.
- **Single-sourced vendor pin** (`scripts/vendor.env`) synced with `Dockerfile` and verified by unit test.
- **Release & QA readiness:** `.github/workflows/docker-build.yml` thin caller of `container-publish.yml@v1.2.0`, hardened `docker/test.sh` smoke test, `pytest-cov` (`make test-cov`, `>=85%` gate in CI), and opt-in Playwright headless Chrome E2E test (`make test-e2e`).
- Rate-limit-exempt `GET /healthz` endpoint returning `{"status": "ok", "version": "<version>"}`.
- Single-sourced package version via `app/__init__.py` (`__version__`) and `[tool.hatch.version]`.
- Shared pooled `httpx.AsyncClient` and per-IP singleflight locking for `GET /api/intel`.
- RFC 9110 weak/multi-value/`*` ETag matching on `GET /favicon.ico` and `/api/probe/etag` plus cached favicon bytes.
- Keyboard-focusable tooltips (`tabindex="0"`, `:focus-visible`) and `prefers-reduced-motion` handling.
- GitHub Actions `security.yml` (CodeQL Python + JS/TS, Trivy fs scan, OSSF Scorecard), Python 3.13/3.14 matrix + Hadolint/ShellCheck job in `checks.yml`, and `docker-compose` Dependabot ecosystem.

### Changed
- **Reframed Login Detection → XS-Leak Exposures:** Relabeled badges to honest **No Leak** / **Leaked** / **Timeout** semantics and pruned 9 dead, 4xx, CORP-blocked, or `SameSite=Lax/Strict`-immune targets (`google`, `facebook`, `x`, `slack`, `linkedin`, `paypal`, `github`, `zoom`, `dropbox`) plus their SVGs; fixed Reddit's trailing slash and allowed `https://*.pinterest.com` in CSP.
- **Breaking:** `X-Forwarded-For` parsing now selects the rightmost IP outside `TRUSTED_PROXIES` instead of the leftmost entry.
- Bumped vendored ThumbmarkJS from `1.10.0` to `1.13.0` (SHA-256 verified).
- Removed unused `app/static/img/{discord,wechat,whatsapp}.svg` icons.

### Fixed
- Gate `cf-ja3-hash`, `cf-ja4`, `cf-ray`, and `cf-ipcountry` on `TRUSTED_PROXIES` in `extract_phase1()` and `/api/receive`.
- Fail fast at startup when `HLID_SECRET` is set but shorter than 16 characters.
- Sanitize `payload["type"]`, bound ThumbmarkJS hash length (4–128 chars), stop logging raw forged cookie values, and handle corrupted non-list JSON state files gracefully.
- Check all duplicate `Content-Length` headers in `SecurityHeadersMiddleware`, add `object-src 'none'` and `https://x.com` to CSP.
- Cap `app_state.json` startup health records at 1,000 while preserving the baseline entry.
- Fix dangling comma in IP address subtitle when city is present without ASN.
- Escape keys and single quotes in `utils.js`, handle non-OK responses in `ipinfo-intel.js`, add `; Secure` and write verification for cookies in `storage-observables.js`, and guard late resolution after timeout in `thumbmark-init.js`.
- Remove unused `python-multipart` dependency and unused `screen` variable in `privacy-signals.js`.
- Harden `Dockerfile` (keep `/app` owned by `root:root`) and `docker-compose.yml` (`read_only: true`, `tmpfs: [/tmp]`, `cap_drop: [ALL]`, `no-new-privileges:true`, `/healthz` healthcheck honoring `ALLOWED_HOSTS`).
- Remove `from __future__ import annotations` and sort imports in `scripts/update-favicons.py`.
