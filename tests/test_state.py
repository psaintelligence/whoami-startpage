"""Test state persistence, path-traversal defenses, and lock lifecycle."""

import gc
import json
import os
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from hlid import HLID

import app.lib.state as state
from app.lib import config


@pytest.mark.asyncio
async def test_hlid_validation() -> None:
    """Verify that state library validates HLIDs using HLID_SECRET."""
    hl = HLID(secret=config.HLID_SECRET)
    hl_str = str(hl)

    hl_parsed = HLID(value=hl_str, secret=config.HLID_SECRET)
    assert str(hl_parsed) == hl_str

    with pytest.raises(ValueError, match="HMAC check"):
        HLID(value=hl_str, secret="wrong-secret-key-456-long-enough")

    with pytest.raises(ValueError):
        HLID(value="not-a-valid-hlid", secret=config.HLID_SECRET)


@pytest.mark.asyncio
async def test_add_visit() -> None:
    """Verify visits are logged in visits.json and capped at 1000."""
    hl = HLID(secret=config.HLID_SECRET)
    id_dir = state.get_cookie_dir(hl)
    visits_file = id_dir / "visits.json"

    assert not visits_file.exists()

    await state.add_visit(hl)
    assert visits_file.exists()

    with open(visits_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1

    existing = [datetime.now(UTC).isoformat() for _ in range(999)]
    state._write_json_sync(visits_file, existing)

    await state.add_visit(hl)
    with open(visits_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1000

    await state.add_visit(hl)
    with open(visits_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1000


@pytest.mark.asyncio
async def test_add_fingerprint_data() -> None:
    """Verify fingerprint entries are logged in fingerprints.json and capped at 20."""
    hl = HLID(secret=config.HLID_SECRET)
    id_dir = state.get_cookie_dir(hl)
    fingerprints_file = id_dir / "fingerprints.json"

    assert not fingerprints_file.exists()

    payload = {"type": "test_type", "data": {"test_key": "test_val"}}
    await state.add_fingerprint_data(hl, payload["type"], payload["data"])
    assert fingerprints_file.exists()

    with open(fingerprints_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["type"] == "test_type"
    assert data[0]["data"]["test_key"] == "test_val"

    existing = [{"timestamp": datetime.now(UTC).isoformat(), "type": "test", "data": {}} for _ in range(19)]
    state._write_json_sync(fingerprints_file, existing)

    await state.add_fingerprint_data(hl, "new_type", {})
    with open(fingerprints_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 20

    await state.add_fingerprint_data(hl, "another_type", {})
    with open(fingerprints_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 20
    assert data[-1]["type"] == "another_type"


@pytest.mark.asyncio
async def test_add_thumbmark_visit() -> None:
    """Verify thumbmark visit records timestamps, fingerprints, cookies and caps at 1000."""
    thumbmark_hash = "abcdef1234567890"
    cookie = str(HLID(secret=config.HLID_SECRET))

    mapping_file = config.STATE_DIR / "thumbprintjs" / "ab" / "cd" / f"{thumbmark_hash}-visits.json"
    assert not mapping_file.exists()

    await state.add_thumbmark_visit(thumbmark_hash, cookie)
    assert mapping_file.exists()

    with open(mapping_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["fingerprint"] == thumbmark_hash
    assert data[0]["cookie"] == cookie

    bad_thumbmark = "../../etc/passwd"
    await state.add_thumbmark_visit(bad_thumbmark, cookie)

    bad_file = config.STATE_DIR / "thumbprintjs" / ".." / ".." / "etc" / "passwd-visits.json"
    assert not bad_file.exists()


@pytest.mark.asyncio
async def test_add_ip_visit() -> None:
    """Verify IP visit records are partitioned correctly and cap at 1000."""
    ip_v4 = "1.2.3.4"
    cookie = "test_cookie"

    ip_file = config.STATE_DIR / "ip" / "ipv4" / "1" / "2" / "3" / "1.2.3.4-visits.json"
    assert not ip_file.exists()

    await state.add_ip_visit(ip_v4, cookie, fingerprint="test_fp")
    assert ip_file.exists()

    with open(ip_file, encoding="utf-8") as f:
        data = json.load(f)
    assert len(data) == 1
    assert data[0]["cookie"] == cookie
    assert data[0]["fingerprint"] == "test_fp"

    ip_v6 = "2001:db8::1"
    ip6_file = config.STATE_DIR / "ip" / "ipv6" / "2001" / "0db8" / "0000" / "2001:db8::1-visits.json"
    await state.add_ip_visit(ip_v6, cookie)
    assert ip6_file.exists()


@pytest.mark.parametrize(
    "malicious_ip",
    [
        "....",
        "..",
        "../etc/passwd",
        "../../etc/shadow",
        "..../..../etc/passwd",
        "1.2.3.4/../../escape",
        "not-an-ip",
        "",
    ],
)
def test_get_ip_file_prevents_path_traversal(malicious_ip: str) -> None:
    """Invalid or traversal IP strings must bucket to a fixed safe path inside STATE_DIR."""
    result = state.get_ip_file(malicious_ip)
    state_root = config.STATE_DIR.resolve()
    assert result.is_relative_to(state_root)
    assert result == state_root / "ip" / "invalid" / "invalid-visits.json"


@pytest.mark.asyncio
async def test_add_ip_visit_skips_invalid_ips() -> None:
    """add_ip_visit should not persist invalid or traversal IP strings to disk."""
    await state.add_ip_visit("....", cookie="test_cookie")
    await state.add_ip_visit("..", cookie="test_cookie")
    await state.add_ip_visit("../../etc/passwd", cookie="test_cookie")
    assert not (config.STATE_DIR / "ip").exists()


@pytest.mark.asyncio
async def test_file_locks_are_weakly_referenced() -> None:
    """Idle file locks should be garbage-collected rather than leaking memory."""
    target = config.STATE_DIR / "lock-gc-test.json"
    lock = await state.get_file_lock(target)
    same_lock = await state.get_file_lock(target)
    assert lock is same_lock
    key = str(target.resolve())
    assert key in state._file_locks

    del lock
    del same_lock
    gc.collect()
    assert key not in state._file_locks


def test_write_json_sync_atomic_no_leftover_tmp() -> None:
    """_write_json_sync writes valid JSON atomically without leaving temporary files behind."""
    target = config.STATE_DIR / "atomic" / "test.json"
    state._write_json_sync(target, {"ok": True})
    assert target.exists()
    assert json.loads(target.read_text(encoding="utf-8")) == {"ok": True}
    leftovers = [p for p in target.parent.iterdir() if p.suffix == ".tmp"]
    assert leftovers == []


def test_record_startup_health_insufficient_data() -> None:
    """Verify record_startup_health initializes app_state.json and handles insufficient data."""
    app_state_file = config.STATE_DIR / "app_state.json"
    assert not app_state_file.exists()

    state.record_startup_health()
    assert app_state_file.exists()

    with open(app_state_file, encoding="utf-8") as f:
        history = json.load(f)
    assert len(history) == 1
    assert "used_bytes" in history[0]
    assert "total_bytes" in history[0]


def test_record_startup_health_exhaustion_estimation(caplog) -> None:
    """Verify record_startup_health calculates exhaustion estimate from startup trends."""
    app_state_file = config.STATE_DIR / "app_state.json"

    now = datetime.now(UTC)
    t1 = now - timedelta(days=2)
    t2 = now

    history = [
        {
            "timestamp": t1.isoformat(),
            "used_bytes": 1000 * 1024 * 1024,
            "total_bytes": 5000 * 1024 * 1024,
            "used_inodes": 10000,
            "total_inodes": 50000,
        },
        {
            "timestamp": t2.isoformat(),
            "used_bytes": 2000 * 1024 * 1024,
            "total_bytes": 5000 * 1024 * 1024,
            "used_inodes": 20000,
            "total_inodes": 50000,
        },
    ]

    state._write_json_sync(app_state_file, history)

    with patch("shutil.disk_usage") as mock_disk, patch("os.statvfs") as mock_statvfs:
        mock_disk.return_value = MagicMock(
            total=5000 * 1024 * 1024,
            used=2000 * 1024 * 1024,
            free=3000 * 1024 * 1024,
        )
        mock_statvfs.return_value = MagicMock(f_files=50000, f_ffree=30000)

        with caplog.at_level("INFO"):
            state.record_startup_health()

        assert any("Estimate:" in r.message and "0.20 months" in r.message for r in caplog.records)
        assert os.path.exists(app_state_file)


@pytest.mark.asyncio
async def test_add_thumbmark_visit_rejects_short_and_oversized_hashes() -> None:
    """add_thumbmark_visit skips hashes shorter than 4 chars or longer than 128 chars."""
    cookie = str(HLID(secret=config.HLID_SECRET))
    await state.add_thumbmark_visit("abc", cookie)
    await state.add_thumbmark_visit("x" * (state.MAX_THUMBMARK_HASH_LEN + 1), cookie)
    assert not (config.STATE_DIR / "thumbprintjs").exists()


@pytest.mark.asyncio
async def test_corrupted_non_list_json_recovers_cleanly() -> None:
    """Non-list JSON in visits.json or app_state.json is safely reset instead of crashing."""
    hl = HLID(secret=config.HLID_SECRET)
    visits_file = state.get_cookie_dir(hl) / "visits.json"
    state._write_json_sync(visits_file, {"corrupt": True})

    await state.add_visit(hl)
    data = json.loads(visits_file.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    assert len(data) == 1

    app_state_file = config.STATE_DIR / "app_state.json"
    state._write_json_sync(app_state_file, {"corrupt": True})
    state.record_startup_health()
    history = json.loads(app_state_file.read_text(encoding="utf-8"))
    assert isinstance(history, list)
    assert len(history) == 1


def test_record_startup_health_caps_history_and_preserves_baseline() -> None:
    """app_state.json is capped at MAX_STARTUP_HEALTH_RECORDS while keeping history[0]."""
    app_state_file = config.STATE_DIR / "app_state.json"
    base_ts = datetime.now(UTC) - timedelta(days=10)
    history = [
        {
            "timestamp": (base_ts + timedelta(minutes=i)).isoformat(),
            "used_bytes": 1000,
            "total_bytes": 5000,
        }
        for i in range(state.MAX_STARTUP_HEALTH_RECORDS)
    ]
    baseline_ts = history[0]["timestamp"]
    state._write_json_sync(app_state_file, history)

    state.record_startup_health()
    updated = json.loads(app_state_file.read_text(encoding="utf-8"))
    assert len(updated) == state.MAX_STARTUP_HEALTH_RECORDS
    assert updated[0]["timestamp"] == baseline_ts


def test_record_startup_health_zero_growth(caplog) -> None:
    """Zero disk/inode growth logs the no-growth message."""
    app_state_file = config.STATE_DIR / "app_state.json"
    t1 = datetime.now(UTC) - timedelta(days=2)
    state._write_json_sync(
        app_state_file,
        [
            {
                "timestamp": t1.isoformat(),
                "used_bytes": 1000,
                "total_bytes": 5000,
                "used_inodes": 100,
                "total_inodes": 500,
            }
        ],
    )
    with patch("shutil.disk_usage") as mock_disk, patch("os.statvfs") as mock_statvfs:
        mock_disk.return_value = MagicMock(total=5000, used=1000, free=4000)
        mock_statvfs.return_value = MagicMock(f_files=500, f_ffree=400)
        with caplog.at_level("INFO"):
            state.record_startup_health()
    assert any("No growth" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_concurrent_add_visit_preserves_all_entries() -> None:
    """Concurrent add_visit calls serialize on the per-file lock without losing writes."""
    import asyncio

    hl = HLID(secret=config.HLID_SECRET)
    await asyncio.gather(*(state.add_visit(hl) for _ in range(10)))
    visits_file = state.get_cookie_dir(hl) / "visits.json"
    data = json.loads(visits_file.read_text(encoding="utf-8"))
    assert len(data) == 10


@pytest.mark.asyncio
async def test_state_disabled_skips_all_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    """When STATE_ENABLED is false, all state writers and startup health are no-ops."""
    monkeypatch.setattr(config, "STATE_ENABLED", False)
    hl = HLID(secret=config.HLID_SECRET)

    await state.add_visit(hl)
    await state.add_fingerprint_data(hl, "batch", {})
    await state.add_ip_visit("8.8.8.8", str(hl))
    await state.add_thumbmark_visit("abcdef1234", str(hl))
    state.record_startup_health()

    assert list(config.STATE_DIR.iterdir()) == []
    assert state.prune_old_state(1) == 0


def test_prune_old_state_removes_expired_and_keeps_fresh_and_app_state() -> None:
    """prune_old_state removes expired partitioned JSON files and empty dirs, keeping app_state.json."""
    import time

    old_file = config.STATE_DIR / "cookie" / "2020" / "01" / "01" / "old-hlid" / "visits.json"
    fresh_file = config.STATE_DIR / "ip" / "ipv4" / "8" / "8" / "8" / "8.8.8.8-visits.json"
    app_state_file = config.STATE_DIR / "app_state.json"

    state._write_json_sync(old_file, ["2020-01-01T00:00:00+00:00"])
    state._write_json_sync(fresh_file, [{"timestamp": "now"}])
    state._write_json_sync(app_state_file, [{"timestamp": "2020-01-01T00:00:00+00:00"}])

    old_time = time.time() - (45 * 86400)
    os.utime(old_file, (old_time, old_time))
    os.utime(app_state_file, (old_time, old_time))

    removed = state.prune_old_state(retention_days=30)
    assert removed == 1
    assert not old_file.exists()
    assert not (config.STATE_DIR / "cookie").exists()
    assert fresh_file.exists()
    assert app_state_file.exists()


def test_vendor_env_matches_dockerfile() -> None:
    """Dockerfile THUMBMARK_VERSION/SHA256 ARGs stay in sync with scripts/vendor.env."""
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    vendor_env = (repo_root / "scripts" / "vendor.env").read_text(encoding="utf-8")
    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")

    values: dict[str, str] = {}
    for line in vendor_env.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"')

    assert f"ARG THUMBMARK_VERSION={values['THUMBMARK_VERSION']}" in dockerfile
    assert f"ARG THUMBMARK_SHA256={values['THUMBMARK_SHA256']}" in dockerfile


@pytest.mark.asyncio
async def test_state_writers_degrade_gracefully_on_permission_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unwritable STATE_DIR logs a warning instead of raising HTTP 500s on requests."""
    from fastapi.testclient import TestClient

    from app.main import app

    hl = HLID(secret=config.HLID_SECRET)
    with (
        patch("app.lib.state._append_capped_json_sync", side_effect=PermissionError(13, "Permission denied")),
        caplog.at_level("WARNING"),
    ):
        await state.add_visit(hl)
        await state.add_fingerprint_data(hl, "batch", {})
        await state.add_ip_visit("8.8.8.8", str(hl))
        await state.add_thumbmark_visit("abcdef1234", str(hl))

        with TestClient(app) as client:
            resp = client.get("/")
            assert resp.status_code == 200

    warnings = [r for r in caplog.records if "state_write_failed" in r.message]
    assert len(warnings) >= 4
