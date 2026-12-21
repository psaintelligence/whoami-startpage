---
description: How to set up the development environment for the whoami-startpage project.
---

# Dev Environment Setup

## Why This Matters

`whoami-startpage` uses `uv` for dependency management. The project **must not** create a repository-local `.venv`; environment variables redirect uv to a shared venv and cache. All uv commands should be run through the project's wrapper script.

## One-Time Dev Setup

```bash
make dev-setup
```

This does two things:

1. `make vendor` — fetches the vendored ThumbmarkJS asset (`app/static/js/thumbmark.umd.js`).
2. `make sync` — runs `./scripts/uv-exec sync --group dev` to install the app and dev/test dependencies.

## Manual Steps (if not using Make)

### 1. Vendor JS assets

```bash
bash scripts/fetch-vendor.sh
```

### 2. Install Python dependencies

```bash
./scripts/uv-exec sync --group dev
```

`--group dev` installs `basedpyright`, `pytest`, `pytest-asyncio`, and `ruff` from `[dependency-groups] dev` in `pyproject.toml`.

### 3. (Optional) GeoIP MMDB files

The app expects MaxMind MMDB files in `$MMDB_DIR` (default `/data/maxmind`). In local development you can set:

```bash
export MMDB_DIR=/path/to/your/mmdb
```

If the files are missing, GeoIP lookups degrade gracefully.

## Re-Sync After pyproject.toml or uv.lock Changes

```bash
make sync
```

Or manually:

```bash
./scripts/uv-exec sync --group dev --frozen
```

## Common Dev Commands

```bash
# Run tests
make test
./scripts/uv-exec run pytest tests/ -v

# Lint
./scripts/uv-exec run ruff check app/

# Format
./scripts/uv-exec run ruff format app/

# Auto-fix lint issues
./scripts/uv-exec run ruff check --fix app/

# Start dev server
make run
MMDB_DIR=/data/maxmind ./scripts/uv-exec run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## DO NOT Do This

```bash
# Wrong — creates a local .venv and ignores project env config
uv sync
uv run pytest

# Wrong — omits dev dependency group, missing pytest/ruff/basedpyright
./scripts/uv-exec sync
```

See `.agents/workflows/uv-commands.md` for the full rationale and raw uv invocations.
