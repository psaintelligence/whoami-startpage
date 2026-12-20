.DEFAULT_GOAL := help

UV_RUN := ./scripts/uv-exec

.PHONY: help dev-setup vendor sync run test favicons docs-sync docs-build docs-serve

help:
	@echo "Usage: make <target>"
	@echo ""
	@echo "  dev-setup   Full one-time dev setup (vendor assets + uv sync)"
	@echo "  vendor      Fetch vendored JS assets (thumbmark.umd.js)"
	@echo "  sync        Install/update Python dependencies via uv"
	@echo "  run         Start the dev server with hot-reload"
	@echo "  test        Run pytest test suite"
	@echo "  favicons    Fetch real site favicons from DuckDuckGo icon service"
	@echo "  docs-sync   Sync documentation dependencies"
	@echo "  docs-build  Build documentation site (--strict)"
	@echo "  docs-serve  Serve documentation locally"

dev-setup: vendor sync

vendor:
	@bash scripts/fetch-vendor.sh

sync:
	@$(UV_RUN) sync --extra test

run:
	@MMDB_VOL=$$(docker volume ls -q | grep -E '(maxmind|geoip)_data' | head -n 1) ; \
	IPINFO_VOL=$$(docker volume ls -q | grep -E 'ipinfo_data' | head -n 1) ; \
	MMDB_DIR=$$(docker volume inspect $$MMDB_VOL --format '{{ .Mountpoint }}' 2>/dev/null || echo "") \
	IPINFO_DIR=$$(docker volume inspect $$IPINFO_VOL --format '{{ .Mountpoint }}' 2>/dev/null || echo "") \
	STATE_DIR=./data \
	$(UV_RUN) run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test:
	@$(UV_RUN) run pytest tests/ -v

favicons:
	@python3 scripts/update-favicons.py

DOCS_VENV := $(HOME)/.local/venvs/whoami-startpage-docs
DOCS_CACHE := /tmp/.uv-cache-whoami-startpage-docs
DOCS_UV := UV_PROJECT_ENVIRONMENT=$(DOCS_VENV) UV_CACHE_DIR=$(DOCS_CACHE) UV_LINK_MODE=copy uv

docs-sync:
	cd docs && $(DOCS_UV) sync

docs-build:
	cd docs && $(DOCS_UV) run mkdocs build --strict

docs-serve:
	cd docs && $(DOCS_UV) run mkdocs serve
