"""Test configuration module."""

import os
from unittest.mock import patch
from pathlib import Path

from app.lib.config import MMDB_DIR, IPINFO_TOKEN


def test_mmdb_dir_default():
    """MMDB_DIR defaults to /data/mmdb."""
    with patch.dict(os.environ, {}, clear=True):
        # Re-import to pick up new env vars
        import importlib
        import app.lib.config

        importlib.reload(app.lib.config)
        assert app.lib.config.MMDB_DIR == Path("/data/mmdb")
        # Restore original module for other tests
        importlib.reload(app.lib.config)


def test_mmdb_dir_custom():
    """MMDB_DIR can be set via environment variable."""
    with patch.dict(os.environ, {"MMDB_DIR": "/custom/path"}):
        import importlib
        import app.lib.config

        importlib.reload(app.lib.config)
        assert app.lib.config.MMDB_DIR == Path("/custom/path")
        importlib.reload(app.lib.config)


def test_ipinfo_token_default():
    """IPINFO_TOKEN defaults to empty string."""
    with patch.dict(os.environ, {}, clear=True):
        import importlib
        import app.lib.config

        importlib.reload(app.lib.config)
        assert app.lib.config.IPINFO_TOKEN == ""
        importlib.reload(app.lib.config)


def test_ipinfo_token_custom():
    """IPINFO_TOKEN can be set via environment variable."""
    with patch.dict(os.environ, {"IPINFO_TOKEN": "secret123"}):
        import importlib
        import app.lib.config

        importlib.reload(app.lib.config)
        assert app.lib.config.IPINFO_TOKEN == "secret123"
        importlib.reload(app.lib.config)
