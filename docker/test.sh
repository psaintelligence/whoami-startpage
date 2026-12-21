#!/usr/bin/env bash
set -euo pipefail

IMAGE="${TEST_IMAGE:?TEST_IMAGE must be set}"
TEST_HOST="whoami.example.com"

run_smoke_case() {
  local label="$1"
  shift
  local cid=""
  echo "Starting container smoke test (${label}) for ${IMAGE}"
  cid="$(docker run -d --rm \
    --read-only \
    --tmpfs /tmp \
    --cap-drop ALL \
    --security-opt no-new-privileges:true \
    -e "ALLOWED_HOSTS=${TEST_HOST}" \
    -e "HLID_SECRET=smoke-test-secret-at-least-16-chars" \
    "$@" \
    "${IMAGE}")"

  local ready=false
  for _ in $(seq 1 30); do
    if docker exec "${cid}" python -c \
      "import urllib.request; req = urllib.request.Request('http://127.0.0.1:8000/healthz', headers={'Host': '${TEST_HOST}'}); r = urllib.request.urlopen(req, timeout=5); assert r.status == 200" >/dev/null 2>&1; then
      ready=true
      break
    fi
    sleep 0.5
  done

  if [ "${ready}" != "true" ]; then
    docker logs "${cid}" || true
    docker stop "${cid}" >/dev/null 2>&1 || true
    echo "::error::Container (${label}) failed /healthz readiness check"
    exit 1
  fi

  if ! docker exec -i "${cid}" python - <<PY
import urllib.error
import urllib.request

HOST = "${TEST_HOST}"
BASE = "http://127.0.0.1:8000"

def req(path, host=HOST, headers=None):
    hdrs = {"Host": host}
    if headers:
        hdrs.update(headers)
    return urllib.request.Request(f"{BASE}{path}", headers=hdrs)

with urllib.request.urlopen(req("/"), timeout=5) as r:
    assert r.status == 200
    body = r.read().decode("utf-8")
    assert "Session Summary" in body, "Missing Session Summary card in HTML"
    assert "Leak &amp; Opsec Checks" in body, "Missing Leak & Opsec Checks card in HTML"
    assert "XS-Leak Exposures" in body, "Missing XS-Leak Exposures card in HTML"
    assert "wsp_uid=" in r.headers.get("Set-Cookie", ""), "Missing wsp_uid cookie"

with urllib.request.urlopen(req("/api/me"), timeout=5) as r:
    assert r.status == 200

with urllib.request.urlopen(req("/api/probe/etag"), timeout=5) as r:
    assert r.status == 200
    etag = r.headers.get("ETag")
    assert etag, "Missing ETag on /api/probe/etag"

try:
    urllib.request.urlopen(req("/api/probe/etag", headers={"If-None-Match": etag}), timeout=5)
    raise AssertionError("Expected HTTP 304 on /api/probe/etag revalidation")
except urllib.error.HTTPError as exc:
    assert exc.code == 304, f"Expected 304, got {exc.code}"
    assert exc.headers.get("X-Cache-Probe-Revalidated") == "true"

try:
    urllib.request.urlopen(req("/healthz", host="evil.invalid"), timeout=5)
    raise AssertionError("Expected HTTP 400 for disallowed Host header")
except urllib.error.HTTPError as exc:
    assert exc.code == 400, f"Expected 400, got {exc.code}"

print("All container smoke checks passed (${label})")
PY
  then
    docker logs "${cid}" || true
    docker stop "${cid}" >/dev/null 2>&1 || true
    exit 1
  fi

  docker stop "${cid}" >/dev/null 2>&1 || true
}

# Mode 1: Bare read-only container with only /tmp writable (must fall back to /tmp/whoami-startpage-data)
run_smoke_case "bare read-only (/tmp fallback)"

# Mode 2: Hardened container with explicit writable /data/state mount
run_smoke_case "read-only + /data/state tmpfs" --tmpfs /data/state
