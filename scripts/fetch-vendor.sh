#!/usr/bin/env bash
# Fetch vendored third-party JS assets for local development.
# In production these are downloaded during the Docker build (see Dockerfile).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATIC_JS="${SCRIPT_DIR}/../app/static/js"

# https://github.com/thumbmarkjs/thumbmarkjs/tags
THUMBMARK_REPO="thumbmarkjs/thumbmarkjs"
THUMBMARK_VERSION="1.10.0"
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
    echo "         Update THUMBMARK_VERSION in $0 to fetch the latest version." >&2
  fi
}

mkdir -p "${STATIC_JS}"

check_latest_tag "${THUMBMARK_REPO}" "${THUMBMARK_VERSION}"

echo "Fetching ThumbmarkJS v${THUMBMARK_VERSION}..."
curl -fsSL "${THUMBMARK_URL}" -o "${THUMBMARK_DEST}"
echo "  -> ${THUMBMARK_DEST}"

echo "Done."
