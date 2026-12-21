"""Test configuration module."""

import importlib
import ipaddress
import os
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest

import app.lib.config


@pytest.fixture(autouse=True)
def _restore_config_hlid_secret() -> Generator[None]:
    """Restore module-level config values after tests reload app.lib.config."""
    orig_secret = app.lib.config.HLID_SECRET
    orig_state_dir = app.lib.config.STATE_DIR
    yield
    app.lib.config.HLID_SECRET = orig_secret
    app.lib.config.STATE_DIR = orig_state_dir


def test_mmdb_dir_default() -> None:
    """MMDB_DIR defaults to /data/maxmind (aligned with docker-compose.yml)."""
    with patch.dict(os.environ, {}, clear=True):
        importlib.reload(app.lib.config)
        mmdb_dir = app.lib.config.MMDB_DIR
        assert mmdb_dir == Path("/data/maxmind")
    importlib.reload(app.lib.config)


def test_mmdb_dir_custom() -> None:
    """MMDB_DIR can be set via environment variable."""
    with patch.dict(os.environ, {"MMDB_DIR": "/custom/path"}):
        importlib.reload(app.lib.config)
        mmdb_dir = app.lib.config.MMDB_DIR
        assert mmdb_dir == Path("/custom/path")
    importlib.reload(app.lib.config)


def test_ipinfo_token_default() -> None:
    """IPINFO_TOKEN defaults to empty string."""
    with patch.dict(os.environ, {}, clear=True):
        importlib.reload(app.lib.config)
        assert app.lib.config.IPINFO_TOKEN == ""
    importlib.reload(app.lib.config)


def test_ipinfo_token_custom() -> None:
    """IPINFO_TOKEN can be set via environment variable."""
    with patch.dict(os.environ, {"IPINFO_TOKEN": "secret123"}):
        importlib.reload(app.lib.config)
        assert app.lib.config.IPINFO_TOKEN == "secret123"
    importlib.reload(app.lib.config)


def test_hlid_secret_ephemeral_when_unset() -> None:
    """When HLID_SECRET is unset, an ephemeral random secret is generated."""
    with patch.dict(os.environ, {}, clear=True):
        importlib.reload(app.lib.config)
        first = app.lib.config.HLID_SECRET
        assert len(first) >= 32
        assert first != "default-fallback-hlid-secret-key-32-chars"

        importlib.reload(app.lib.config)
        second = app.lib.config.HLID_SECRET
        assert first != second
    importlib.reload(app.lib.config)


def test_hlid_secret_custom() -> None:
    """HLID_SECRET honors an explicit environment value."""
    with patch.dict(os.environ, {"HLID_SECRET": "explicit-secret-value-at-least-16"}):
        importlib.reload(app.lib.config)
        assert app.lib.config.HLID_SECRET == "explicit-secret-value-at-least-16"
    importlib.reload(app.lib.config)


def test_hlid_secret_too_short_raises() -> None:
    """HLID_SECRET shorter than 16 characters fails fast at startup."""
    with (
        patch.dict(os.environ, {"HLID_SECRET": "too-short"}),
        pytest.raises(ValueError, match="at least 16 characters"),
    ):
        importlib.reload(app.lib.config)
    importlib.reload(app.lib.config)


def test_trusted_proxies_parsing() -> None:
    """parse_trusted_proxies parses CIDRs and ignores invalid tokens."""
    nets = app.lib.config.parse_trusted_proxies("127.0.0.1/32, 10.0.0.0/8, not-a-cidr, ::1/128")
    assert nets == (
        ipaddress.ip_network("127.0.0.1/32"),
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("::1/128"),
    )


def test_allowed_hosts_parsing() -> None:
    """parse_allowed_hosts splits comma-separated hostnames and falls back to ['*']."""
    assert app.lib.config.parse_allowed_hosts("whoami.example.com, *.example.com") == [
        "whoami.example.com",
        "*.example.com",
    ]
    assert app.lib.config.parse_allowed_hosts("   ") == ["*"]


def test_state_retention_days_parsing() -> None:
    """parse_state_retention_days accepts >=0 ints and falls back to default on bad values."""
    assert app.lib.config.parse_state_retention_days("14") == 14
    assert app.lib.config.parse_state_retention_days("0") == 0
    assert app.lib.config.parse_state_retention_days("") == app.lib.config.DEFAULT_STATE_RETENTION_DAYS
    assert app.lib.config.parse_state_retention_days("-5") == app.lib.config.DEFAULT_STATE_RETENTION_DAYS
    assert app.lib.config.parse_state_retention_days("abc") == app.lib.config.DEFAULT_STATE_RETENTION_DAYS


def test_resolve_default_state_dir_prefers_first_writable(tmp_path: Path) -> None:
    """resolve_default_state_dir selects the first writable candidate in order."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    with patch("app.lib.config._is_writable_path", side_effect=[False, True]):
        assert app.lib.config.resolve_default_state_dir((first, second)) == second


def test_resolve_default_state_dir_falls_back_to_tmp() -> None:
    """When all candidates report unwritable, fallback returns the last (/tmp) candidate."""
    c1 = Path("/data/state")
    c2 = Path("/app/data")
    c3 = Path("/tmp/whoami-startpage-data")
    with patch("app.lib.config._is_writable_path", return_value=False):
        assert app.lib.config.resolve_default_state_dir((c1, c2, c3)) == c3


def test_state_dir_explicit_env_override(tmp_path: Path) -> None:
    """Explicit STATE_DIR env var overrides automatic fallback resolution."""
    custom = tmp_path / "custom-state"
    with patch.dict(os.environ, {"STATE_DIR": str(custom)}):
        importlib.reload(app.lib.config)
        assert custom == app.lib.config.STATE_DIR
    importlib.reload(app.lib.config)
