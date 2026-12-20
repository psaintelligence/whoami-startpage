# Development

`whoami-startpage` uses [`uv`](https://docs.astral.sh/uv/) with isolated virtual environments kept strictly outside the repository (`~/.local/venvs/whoami-startpage` and `~/.local/venvs/whoami-startpage-docs`).

## Quick Setup

```bash
make dev-setup   # fetch vendored JS assets + sync Python deps
make sync        # sync Python dependencies only
```

## Running Tests & Docs

```bash
make test        # run pytest suite
make docs-build  # build this MkDocs site with --strict
make docs-serve  # preview docs locally
```

## Running Locally

If you want local GeoIP enrichment, start the `geoipupdate` container and point `MMDB_DIR` at its volume:

```bash
docker compose up -d geoipupdate
docker volume inspect wsp_geoip_data --format '{{ .Mountpoint }}'
```

Then start the app with hot-reload:

```bash
make run
```

Without MaxMind credentials, GeoIP rows display `—` and the rest of the app runs normally.
