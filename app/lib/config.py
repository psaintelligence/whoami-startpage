import os
from pathlib import Path

# Directory containing GeoLite2-City.mmdb and GeoLite2-ASN.mmdb
MMDB_DIR: Path = Path(os.getenv("MMDB_DIR", "/data/mmdb"))

# IPinfo.io token — optional; intel card degrades gracefully when absent
IPINFO_TOKEN: str = os.getenv("IPINFO_TOKEN", "")

# State directory for visitor persistence
_default_state = "/data"
try:
    # If /data does not exist and we cannot write to its parent, or /data exists but isn't writable
    if not os.path.exists(_default_state):
        # Check if parent is writable (on Unix / is the parent of /data)
        if not os.access("/", os.W_OK):
            _default_state = str(Path(__file__).parent.parent.parent / "data")
    elif not os.access(_default_state, os.W_OK):
        _default_state = str(Path(__file__).parent.parent.parent / "data")
except Exception:
    _default_state = str(Path(__file__).parent.parent.parent / "data")

STATE_DIR: Path = Path(os.getenv("STATE_DIR", _default_state))

# Secret key for HLID signature validation (minimum 16 characters)
HLID_SECRET: str = os.getenv("HLID_SECRET", "default-fallback-hlid-secret-key-32-chars")
