# Environment Guidelines

## Strictly No Local `.venv`

**⚠️ CRITICAL RULE: NEVER create a local `.venv` directory inside the repository.**

All dependency management and execution must be isolated from the repository path to ensure a clean monorepo experience and prevent state pollution. 

### Enforcing the Rule
Whenever you use `uv` to install dependencies, run scripts, execute tests, or start the application, you **MUST** prefix the command with environment variables that point the virtual environment to `${HOME}/.local/venvs/whoami-startpage` and the cache to the `/tmp/` directory, and explicitly use copy linking.

> **Recommended Alternative:** To avoid formatting-sensitive command prefix checks and prevent accidental local `.venv` creation, use the provided wrapper script [uv-exec](../../scripts/uv-exec) located in `scripts/`:
> ```bash
> ./scripts/uv-exec <command>
> ```
> For example: `./scripts/uv-exec run pytest tests/` or `./scripts/uv-exec run uvicorn app.main:app`.

> [!NOTE]
> The container image builds its virtual environment at `/app/.venv` inside the image (`Dockerfile`), which is intentional and does not violate the host no-local-`.venv` rule.

If running `uv` directly, you must use this exact multiline prefix structure:
```bash
UV_PROJECT_ENVIRONMENT=${HOME}/.local/venvs/whoami-startpage \
UV_CACHE_DIR=/tmp/.uv-cache-whoami-startpage \
UV_LINK_MODE=copy \
uv <command>
```

**Example (Running the dev server):**
```bash
UV_PROJECT_ENVIRONMENT=${HOME}/.local/venvs/whoami-startpage \
UV_CACHE_DIR=/tmp/.uv-cache-whoami-startpage \
UV_LINK_MODE=copy \
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Failure to use this prefix may result in a `.venv` being created in the workspace, which is strictly prohibited.
