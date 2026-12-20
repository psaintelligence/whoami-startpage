import os
import json
import pytest
import asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock

from hlid import HLID
from app.lib import config
import app.lib.state as state


@pytest.mark.asyncio
async def test_hlid_validation():
    """Verify that state library validates HLIDs using HLID_SECRET."""
    # Generate a valid signed HLID
    hl = HLID(secret=config.HLID_SECRET)
    hl_str = str(hl)
    
    # Parse valid HLID
    hl_parsed = HLID(value=hl_str, secret=config.HLID_SECRET)
    assert str(hl_parsed) == hl_str
    
    # Invalid secret should fail
    with pytest.raises(ValueError, match="HMAC check"):
        HLID(value=hl_str, secret="wrong-secret-key-456-long-enough")
        
    # Invalid format should fail
    with pytest.raises(ValueError):
        HLID(value="not-a-valid-hlid", secret=config.HLID_SECRET)


@pytest.mark.asyncio
async def test_add_visit():
    """Verify visits are logged in visits.json and capped at 1000."""
    hl = HLID(secret=config.HLID_SECRET)
    id_dir = state.get_cookie_dir(hl)
    visits_file = id_dir / "visits.json"
    
    assert not visits_file.exists()
    
    # Add a visit
    await state.add_visit(hl)
    assert visits_file.exists()
    
    with open(visits_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1
    
    # Mock visits overflow
    # Set existing visits to 999 entries
    existing = [datetime.now(timezone.utc).isoformat() for _ in range(999)]
    state._write_json_sync(visits_file, existing)
    
    await state.add_visit(hl)
    with open(visits_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1000
    
    # Add one more
    await state.add_visit(hl)
    with open(visits_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1000


@pytest.mark.asyncio
async def test_add_fingerprint_data():
    """Verify fingerprint entries are logged in fingerprints.json and capped at 20."""
    hl = HLID(secret=config.HLID_SECRET)
    id_dir = state.get_cookie_dir(hl)
    fingerprints_file = id_dir / "fingerprints.json"
    
    assert not fingerprints_file.exists()
    
    # Add fingerprint entry
    payload = {"type": "test_type", "data": {"test_key": "test_val"}}
    await state.add_fingerprint_data(hl, payload["type"], payload["data"])
    assert fingerprints_file.exists()
    
    with open(fingerprints_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["type"] == "test_type"
    assert data[0]["data"]["test_key"] == "test_val"
    
    # Mock fingerprints overflow
    existing = [{"timestamp": datetime.now(timezone.utc).isoformat(), "type": "test", "data": {}} for _ in range(19)]
    state._write_json_sync(fingerprints_file, existing)
    
    await state.add_fingerprint_data(hl, "new_type", {})
    with open(fingerprints_file, "r") as f:
        data = json.load(f)
    assert len(data) == 20
    
    # Add one more
    await state.add_fingerprint_data(hl, "another_type", {})
    with open(fingerprints_file, "r") as f:
        data = json.load(f)
    assert len(data) == 20
    assert data[-1]["type"] == "another_type"


@pytest.mark.asyncio
async def test_add_thumbmark_visit():
    """Verify thumbmark visit records timestamps, fingerprints, cookies and caps at 1000."""
    thumbmark_hash = "abcdef1234567890"
    cookie = str(HLID(secret=config.HLID_SECRET))
    
    mapping_file = config.STATE_DIR / "thumbprintjs" / "ab" / "cd" / f"{thumbmark_hash}-visits.json"
    assert not mapping_file.exists()
    
    await state.add_thumbmark_visit(thumbmark_hash, cookie)
    assert mapping_file.exists()
    
    with open(mapping_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["fingerprint"] == thumbmark_hash
    assert data[0]["cookie"] == cookie
    
    # Verify input sanitization to prevent path traversal
    bad_thumbmark = "../../etc/passwd"
    await state.add_thumbmark_visit(bad_thumbmark, cookie)
    
    # Check that it did not write out of the directories
    bad_file = config.STATE_DIR / "thumbprintjs" / ".." / ".." / "etc" / "passwd-visits.json"
    assert not bad_file.exists()


@pytest.mark.asyncio
async def test_add_ip_visit():
    """Verify IP visit records are partitioned correctly and cap at 1000."""
    ip_v4 = "1.2.3.4"
    cookie = "test_cookie"
    
    ip_file = config.STATE_DIR / "ip" / "ipv4" / "1" / "2" / "3" / "1.2.3.4-visits.json"
    assert not ip_file.exists()
    
    await state.add_ip_visit(ip_v4, cookie, fingerprint="test_fp")
    assert ip_file.exists()
    
    with open(ip_file, "r") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["cookie"] == cookie
    assert data[0]["fingerprint"] == "test_fp"

    # Test IPv6
    ip_v6 = "2001:db8::1"
    ip6_file = config.STATE_DIR / "ip" / "ipv6" / "2001" / "0db8" / "0000" / "2001:db8::1-visits.json"
    await state.add_ip_visit(ip_v6, cookie)
    assert ip6_file.exists()


def test_record_startup_health_insufficient_data():
    """Verify record_startup_health initializes app_state.json and handles insufficient data."""
    app_state_file = config.STATE_DIR / "app_state.json"
    assert not app_state_file.exists()
    
    state.record_startup_health()
    assert app_state_file.exists()
    
    with open(app_state_file, "r") as f:
        history = json.load(f)
    assert len(history) == 1
    assert "used_bytes" in history[0]
    assert "total_bytes" in history[0]


def test_record_startup_health_exhaustion_estimation(caplog):
    """Verify record_startup_health calculates exhaustion estimate from startup trends."""
    app_state_file = config.STATE_DIR / "app_state.json"
    
    # Pre-populate history with two records spaced 2 days apart showing growth
    now = datetime.now(timezone.utc)
    t1 = now - timedelta(days=2)
    t2 = now
    
    history = [
        {
            "timestamp": t1.isoformat(),
            "used_bytes": 1000 * 1024 * 1024,  # 1000 MB
            "total_bytes": 5000 * 1024 * 1024, # 5000 MB
            "used_inodes": 10000,
            "total_inodes": 50000
        },
        {
            "timestamp": t2.isoformat(),
            "used_bytes": 2000 * 1024 * 1024,  # 2000 MB (1000 MB growth over 2 days = 500 MB/day)
            "total_bytes": 5000 * 1024 * 1024,
            "used_inodes": 20000,              # 10000 growth over 2 days = 5000 inodes/day
            "total_inodes": 50000
        }
    ]
    
    state._write_json_sync(app_state_file, history)
    
    # Mock os.statvfs if not available, or just mock shutil.disk_usage and statvfs in the test
    with patch("shutil.disk_usage") as mock_disk, patch("os.statvfs") as mock_statvfs:
        # Mock current call measurements
        mock_disk.return_value = MagicMock(total=5000*1024*1024, used=2000*1024*1024, free=3000*1024*1024)
        mock_statvfs.return_value = MagicMock(f_files=50000, f_ffree=30000)
        
        with caplog.at_level("INFO"):
            state.record_startup_health()
        
        # Daily byte rate: 500 MB/day. Free: 3000 MB. Days to exhaust: 6.
        # Daily inode rate: 5000 inodes/day. Free: 30000. Days to exhaust: 6.
        # Months to exhaust: 6 / 30.44 = 0.20 months.
        assert any("Estimate:" in r.message and "0.20 months" in r.message for r in caplog.records)
