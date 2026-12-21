#!/usr/bin/env bash
# Fetch and SHA-256 verify vendored third-party JS assets for local development.
# In production these are downloaded and verified during the Docker build (see Dockerfile).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATIC_JS="${SCRIPT_DIR}/../app/static/js"

# https://github.com/thumbmarkjs/thumbmarkjs/tags
THUMBMARK_REPO="thumbmarkjs/thumbmarkjs"
VENDOR_ENV="${SCRIPT_DIR}/vendor.env"
THUMBMARK_VERSION="$(sed -n 's/^THUMBMARK_VERSION="\([^"]*\)"$/\1/p' "${VENDOR_ENV}")"
THUMBMARK_SHA256="$(sed -n 's/^THUMBMARK_SHA256="\([^"]*\)"$/\1/p' "${VENDOR_ENV}")"
: "${THUMBMARK_VERSION:?THUMBMARK_VERSION missing in ${VENDOR_ENV}}"
: "${THUMBMARK_SHA256:?THUMBMARK_SHA256 missing in ${VENDOR_ENV}}"
THUMBMARK_URL="https://cdn.jsdelivr.net/npm/@thumbmarkjs/thumbmarkjs@${THUMBMARK_VERSION}/dist/thumbmark.umd.js"
THUMBMARK_DEST="${STATIC_JS}/thumbmark.umd.js"

version_lte() {
  [ "$1" = "$(printf '%s\n' "$1" "$2" | sort -V | head -n1)" ]
}

version_lt() {
  [ "$1" != "$2" ] && version_lte "$1" "$2"
}

check_latest_tag() {
  local repo="$1"
  local pinned="$2"
  local api_url="https://api.github.com/repos/${repo}/tags?per_page=1"
  local latest_json latest_tag latest_version

  latest_json=$(curl -fsSL --max-time 10 "${api_url}" 2>/dev/null) || {
    echo "WARNING: could not reach GitHub API to check for newer ThumbmarkJS release." >&2
    return
  }

  latest_tag=$(printf '%s' "${latest_json}" | grep -oE '"name":\s*"v?[^"]+"' | head -n1 | sed -E 's/.*"v?([^"]+)".*/\1/')
  latest_version="${latest_tag#v}"

  if [ -z "${latest_version}" ]; then
    echo "WARNING: could not parse latest ThumbmarkJS tag from GitHub API." >&2
    return
  fi

  if version_lt "${pinned}" "${latest_version}"; then
    echo "WARNING: ThumbmarkJS v${latest_version} is available; this script is pinned to v${pinned}." >&2
    echo "         Update THUMBMARK_VERSION and THUMBMARK_SHA256 in $0 and Dockerfile." >&2
  fi
}

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual

  if command -v sha256sum >/dev/null 2>&1; then
    actual=$(sha256sum "${file}" | awk '{print $1}')
  elif command -v shasum >/dev/null 2>&1; then
    actual=$(shasum -a 256 "${file}" | awk '{print $1}')
  else
    echo "ERROR: neither sha256sum nor shasum is available to verify ${file}" >&2
    return 1
  fi

  if [ "${actual}" != "${expected}" ]; then
    echo "ERROR: SHA-256 mismatch for ${file}" >&2
    echo "  expected: ${expected}" >&2
    echo "  actual:   ${actual}" >&2
    return 1
  fi
}

mkdir -p "${STATIC_JS}"

check_latest_tag "${THUMBMARK_REPO}" "${THUMBMARK_VERSION}"

tmp_file="$(mktemp "${STATIC_JS}/.thumbmark.umd.js.XXXXXX")"
trap 'rm -f "${tmp_file}"' EXIT

echo "Fetching ThumbmarkJS v${THUMBMARK_VERSION}..."
curl -fsSL "${THUMBMARK_URL}" -o "${tmp_file}"
verify_sha256 "${tmp_file}" "${THUMBMARK_SHA256}"
mv "${tmp_file}" "${THUMBMARK_DEST}"
echo "  -> ${THUMBMARK_DEST} (SHA-256 verified)"

echo "Done."
