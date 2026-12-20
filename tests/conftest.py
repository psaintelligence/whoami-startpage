import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    """Provide a test client for FastAPI application."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def mock_state_dir(tmp_path, monkeypatch):
    """Automatically isolate STATE_DIR to a temporary folder for all tests."""
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    import app.lib.config
    monkeypatch.setattr(app.lib.config, "STATE_DIR", tmp_path)


@pytest.fixture(autouse=True)
def cleanup():
    """Reset module state between tests."""
    yield
    import app.lib.geoip

    # Close and reset geoip database readers
    if app.lib.geoip._city_db is not None:
        app.lib.geoip._city_db.close()
        app.lib.geoip._city_db = None
    if app.lib.geoip._asn_db is not None:
        app.lib.geoip._asn_db.close()
        app.lib.geoip._asn_db = None
    # Clear IPinfo cache
    from app.routes.api import IPINFO_CACHE

    IPINFO_CACHE.clear()
