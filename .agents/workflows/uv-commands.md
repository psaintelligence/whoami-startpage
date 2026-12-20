---
description: Guidelines for running uv commands to prevent creating local .venv folders.
---

# uv Command Guidelines

When running `uv` commands (like `uv run pytest`, `uv run ruff`, etc.), you **MUST** set environment variables that redirect the virtual environment to `${HOME}/.local/venvs/whoami-startpage` and the cache directory to `/tmp`. This keeps the repository free of a local `.venv`.

## 1. Recommended Method: Use the Wrapper Script

```bash
./scripts/uv-exec <command>
```

The wrapper exports exactly the required environment variables and then executes `uv` with the arguments you pass through.

**Examples:**

```bash
# Run tests
./scripts/uv-exec run pytest tests/ -v

# Lint
./scripts/uv-exec run ruff check app/

# Format
./scripts/uv-exec run ruff format app/

# Auto-fix
./scripts/uv-exec run ruff check --fix app/

# Sync dependencies
./scripts/uv-exec sync --extra test

# Start dev server
./scripts/uv-exec run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The Makefile already uses the wrapper, so `make test`, `make sync`, and `make run` are safe shortcuts.

## 2. Alternative Method: Raw uv Commands

If you must run `uv` directly, use this exact multiline pattern:

```bash
UV_PROJECT_ENVIRONMENT=${HOME}/.local/venvs/whoami-startpage \
UV_CACHE_DIR=/tmp/.uv-cache-whoami-startpage \
UV_LINK_MODE=copy \
uv <command>
```

**Examples:**

```bash
UV_PROJECT_ENVIRONMENT=${HOME}/.local/venvs/whoami-startpage \
UV_CACHE_DIR=/tmp/.uv-cache-whoami-startpage \
UV_LINK_MODE=copy \
uv run pytest tests/ -v
```

```bash
UV_PROJECT_ENVIRONMENT=${HOME}/.local/venvs/whoami-startpage \
UV_CACHE_DIR=/tmp/.uv-cache-whoami-startpage \
UV_LINK_MODE=copy \
uv sync --extra test
```

## Required Environment Variables

| Variable | Value | Why |
|---|---|---|
| `UV_PROJECT_ENVIRONMENT` | `${HOME}/.local/venvs/whoami-startpage` | Shared project venv outside the repo. |
| `UV_CACHE_DIR` | `/tmp/.uv-cache-whoami-startpage` | Isolated uv cache in `/tmp`. |
| `UV_LINK_MODE` | `copy` | Avoids symlink issues across mounts/network file systems. |

## Common Mistakes

- **Running `uv` without the wrapper or env prefix.** This creates `.venv/` in the repository and ignores the project's required cache/link settings.
- **Using `--group dev` instead of `--extra test`.** `whoami-startpage` defines dev/test dependencies under `[project.optional-dependencies] test`, not a dependency group.
- **Forgetting `--extra test`.** Without it, `pytest` and `pytest-asyncio` will not be installed.
