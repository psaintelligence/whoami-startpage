.DEFAULT_GOAL := help

UV_RUN := ./scripts/uv-exec

DOCS_VENV := $(HOME)/.local/venvs/whoami-startpage-docs
DOCS_CACHE := /tmp/.uv-cache-whoami-startpage-docs
DOCS_UV := UV_PROJECT_ENVIRONMENT=$(DOCS_VENV) UV_CACHE_DIR=$(DOCS_CACHE) UV_LINK_MODE=copy uv

.PHONY: help dev-setup vendor sync lint format lint-fix typecheck run test favicons clean docs-sync docs-build docs-serve

help:
	@echo "Usage: make <target>"
	@echo ""
	@echo "  dev-setup   Full one-time dev setup (vendor assets + uv sync)"
	@echo "  vendor      Fetch and verify vendored JS assets (thumbmark.umd.js)"
	@echo "  sync        Install/update Python dependencies via uv"
	@echo "  lint        Run ruff lint and format checks"
	@echo "  format      Format Python code with ruff"
	@echo "  lint-fix    Auto-fix ruff issues and format"
	@echo "  typecheck   Run basedpyright type checker"
	@echo "  test        Run pytest test suite"
	@echo "  run         Start the dev server with hot-reload"
	@echo "  favicons    Fetch real site favicons from DuckDuckGo icon service"
	@echo "  clean       Remove build and cache artifacts"
	@echo "  docs-sync   Sync documentation dependencies"
	@echo "  docs-build  Build documentation site (--strict)"
	@echo "  docs-serve  Serve documentation locally"

dev-setup: vendor sync

vendor:
	@bash scripts/fetch-vendor.sh

sync:
	@$(UV_RUN) sync --group dev

lint:
	@$(UV_RUN) run --group dev ruff check app tests
	@$(UV_RUN) run --group dev ruff format --check app tests

format:
	@$(UV_RUN) run --group dev ruff format app tests

lint-fix:
	@$(UV_RUN) run --group dev ruff check --fix app tests
	@$(UV_RUN) run --group dev ruff format app tests

typecheck:
	@$(UV_RUN) run --group dev basedpyright

run:
	@MMDB_VOL=$$(docker volume ls -q | grep -E '(maxmind|geoip)_data' | head -n 1) ; \
	MMDB_DIR=$$(docker volume inspect $$MMDB_VOL --format '{{ .Mountpoint }}' 2>/dev/null || echo "") \
	STATE_DIR=./data \
	$(UV_RUN) run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test:
	@$(UV_RUN) run --group dev pytest tests/ -v

favicons:
	@python3 scripts/update-favicons.py

clean:
	rm -rf dist build *.egg-info .pytest_cache .ruff_cache htmlcov .coverage docs/site docs/.cache
	find app tests -type d -name __pycache__ -prune -exec rm -rf {} +

docs-sync:
	cd docs && $(DOCS_UV) sync

docs-build:
	cd docs && $(DOCS_UV) run zensical build --clean --strict

docs-serve:
	cd docs && $(DOCS_UV) run zensical serve
