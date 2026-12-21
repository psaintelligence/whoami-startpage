# Development

`whoami-startpage` uses [`uv`](https://docs.astral.sh/uv/) with isolated virtual environments kept strictly outside the repository (`~/.local/venvs/whoami-startpage` and `~/.local/venvs/whoami-startpage-docs`).

## Quick Setup

```bash
make dev-setup   # fetch & SHA-256 verify vendored JS assets + sync Python dev deps
make sync        # sync Python dev dependencies only
```

## Checks, Tests & Docs

```bash
make lint        # run ruff check and ruff format --check
make format      # format Python code with ruff
make typecheck   # run basedpyright (standard mode)
make test        # run pytest unit/integration suite
make test-cov    # run pytest with coverage report (>=85%)
make test-e2e    # run headless Chrome E2E smoke test (Playwright)
make docker-test # build image and run hardened container smoke test
make docs-build  # build this Zensical docs site with --clean --strict
make docs-serve  # preview docs locally
make clean       # remove build and cache artifacts
```

## Running Locally

If you want local GeoIP enrichment, start the `maxmind_data_update` container so `make run` can discover its volume automatically:

```bash
docker compose up -d maxmind_data_update
```

Then start the app with hot-reload on `http://127.0.0.1:8000`:

```bash
make run
```

Without MaxMind credentials, GeoIP rows display `—` and the rest of the app runs normally.
