from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Generator[TestClient]:
    """Provide a test client with default peer host ('testclient', untrusted)."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def trusted_client() -> Generator[TestClient]:
    """Provide a test client whose direct peer is a trusted loopback proxy."""
    with TestClient(app, client=("127.0.0.1", 50000)) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def mock_state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Automatically isolate STATE_DIR to a temporary folder for all tests."""
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    import app.lib.config

    monkeypatch.setattr(app.lib.config, "STATE_DIR", tmp_path)


@pytest.fixture(autouse=True)
def cleanup() -> Generator[None]:
    """Reset module state between tests."""
    yield
    import asyncio

    import app.lib.geoip
    from app.routes.api import IPINFO_CACHE, close_http_client

    app.lib.geoip.close_readers()
    IPINFO_CACHE.clear()
    asyncio.run(close_http_client())
