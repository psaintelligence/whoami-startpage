import asyncio
import contextlib
import ipaddress
import json
import os
import shutil
import tempfile
import weakref
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hlid import HLID

from app.lib import config
from app.lib.logger import get_logger

logger = get_logger("wsp.state")

# Hardcoded limit constants
MAX_VISITS_LIMIT = 1000
MAX_FINGERPRINTS_LIMIT = 20
MAX_THUMBMARK_MAPPING_LIMIT = 1000
MIN_THUMBMARK_HASH_LEN = 4

# Rate and exhaustion calculation constants
MIN_TIME_DELTA_SECONDS = 3600  # 1 hour
SECONDS_PER_DAY = 86400.0
DAYS_PER_MONTH = 30.44

# Weakly-referenced asyncio locks per file path so idle locks are garbage-collected
_file_locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()


async def get_file_lock(path: Path) -> asyncio.Lock:
    """Retrieve or create an asyncio Lock for a specific file path."""
    path_str = str(path.resolve())
    lock = _file_locks.get(path_str)
    if lock is None:
        lock = asyncio.Lock()
        _file_locks[path_str] = lock
    return lock


def _ensure_within_state_dir(path: Path) -> Path:
    """Verify that a resolved path stays strictly inside STATE_DIR."""
    state_root = config.STATE_DIR.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(state_root):
        raise ValueError(f"Path escapes STATE_DIR: {resolved}")
    return resolved


def _read_json_sync(path: Path) -> Any:
    """Read a JSON file synchronously."""
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error("file_read_error", extra={"path": str(path), "error": str(e)})
        return None


def _write_json_sync(path: Path, data: Any) -> None:
    """Write a JSON file atomically using a unique temporary file and os.replace()."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            json.dump(data, tmp_file, indent=2, ensure_ascii=False)
            tmp_file.flush()
        os.replace(tmp_path, path)
    except Exception as e:
        logger.error("file_write_error", extra={"path": str(path), "error": str(e)})
        if tmp_path is not None and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.remove(tmp_path)
        raise


async def read_json(path: Path) -> Any:
    """Read a JSON file asynchronously in a separate thread."""
    return await asyncio.to_thread(_read_json_sync, path)


async def write_json(path: Path, data: Any) -> None:
    """Write a JSON file atomically and asynchronously in a separate thread."""
    await asyncio.to_thread(_write_json_sync, path, data)


def get_cookie_dir(hl: HLID) -> Path:
    """Calculate the partitioned directory for a given HLID."""
    hlid_year = f"{hl.datetime.year:04d}"
    hlid_month = f"{hl.datetime.month:02d}"
    hlid_day = f"{hl.datetime.day:02d}"
    hlid_full = str(hl)
    return _ensure_within_state_dir(config.STATE_DIR / "cookie" / hlid_year / hlid_month / hlid_day / hlid_full)


async def add_visit(hl: HLID) -> None:
    """Record a visit timestamp for a given HLID, keeping up to last 1000."""
    cookie_dir = get_cookie_dir(hl)
    visits_file = cookie_dir / "visits.json"

    lock = await get_file_lock(visits_file)
    async with lock:
        visits = await read_json(visits_file) or []
        now_str = datetime.now(UTC).isoformat()
        visits.append(now_str)
        if len(visits) > MAX_VISITS_LIMIT:
            visits = visits[-MAX_VISITS_LIMIT:]
        await write_json(visits_file, visits)


async def add_fingerprint_data(hl: HLID, payload_type: str, data: dict[str, Any]) -> None:
    """Record client fingerprint payload for a given HLID, keeping up to last 20."""
    cookie_dir = get_cookie_dir(hl)
    fingerprints_file = cookie_dir / "fingerprints.json"

    lock = await get_file_lock(fingerprints_file)
    async with lock:
        fingerprints = await read_json(fingerprints_file) or []
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "type": payload_type,
            "data": data,
        }
        fingerprints.append(record)
        if len(fingerprints) > MAX_FINGERPRINTS_LIMIT:
            fingerprints = fingerprints[-MAX_FINGERPRINTS_LIMIT:]
        await write_json(fingerprints_file, fingerprints)


def get_ip_file(ip: str) -> Path:
    """Calculate the partitioned filepath for tracking an IP address."""
    try:
        ip_obj = ipaddress.ip_address(ip.strip())
    except ValueError:
        return _ensure_within_state_dir(config.STATE_DIR / "ip" / "invalid" / "invalid-visits.json")

    if ip_obj.version == 4:
        normalized = str(ip_obj)
        octets = normalized.split(".")
        candidate = config.STATE_DIR / "ip" / "ipv4" / octets[0] / octets[1] / octets[2] / f"{normalized}-visits.json"
    else:
        normalized = ip_obj.compressed
        parts = ip_obj.exploded.split(":")
        candidate = config.STATE_DIR / "ip" / "ipv6" / parts[0] / parts[1] / parts[2] / f"{normalized}-visits.json"

    return _ensure_within_state_dir(candidate)


async def add_ip_visit(ip: str, cookie: str, fingerprint: str | None = None) -> None:
    """Record a visit from a valid IP address with associated cookie and fingerprint, keeping last 1000."""
    if not ip:
        return
    try:
        ipaddress.ip_address(ip.strip())
    except ValueError:
        return

    ip_file = get_ip_file(ip)
    lock = await get_file_lock(ip_file)
    async with lock:
        visits = await read_json(ip_file) or []
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "cookie": cookie,
            "fingerprint": fingerprint,
        }
        visits.append(record)
        if len(visits) > MAX_VISITS_LIMIT:
            visits = visits[-MAX_VISITS_LIMIT:]
        await write_json(ip_file, visits)


async def add_thumbmark_visit(thumbmark_hash: str, cookie: str) -> None:
    """Record a visit associated with a ThumbmarkJS hash, keeping last 1000."""
    if not thumbmark_hash or not cookie:
        return
    thumbmark_hash = "".join(c for c in thumbmark_hash if c.isalnum() or c in ("-", "_")).strip()
    cookie = "".join(c for c in cookie if c.isalnum() or c in ("-", "_")).strip()

    if len(thumbmark_hash) < MIN_THUMBMARK_HASH_LEN:
        return

    first_two = thumbmark_hash[:2]
    second_two = thumbmark_hash[2:4]

    mapping_file = _ensure_within_state_dir(
        config.STATE_DIR / "thumbprintjs" / first_two / second_two / f"{thumbmark_hash}-visits.json"
    )

    lock = await get_file_lock(mapping_file)
    async with lock:
        visits = await read_json(mapping_file) or []
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "fingerprint": thumbmark_hash,
            "cookie": cookie,
        }
        visits.append(record)
        if len(visits) > MAX_THUMBMARK_MAPPING_LIMIT:
            visits = visits[-MAX_THUMBMARK_MAPPING_LIMIT:]
        await write_json(mapping_file, visits)


def record_startup_health() -> None:
    """Measure disk space and inode usage, save to app_state.json, and log rate-to-exhaustion report."""
    try:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.error(f"Error creating state directory {config.STATE_DIR}: {e}")
        return

    # 1. Measure disk usage
    try:
        usage = shutil.disk_usage(config.STATE_DIR)
        total_bytes = usage.total
        used_bytes = usage.used
        free_bytes = usage.free
    except Exception as e:
        logger.error(f"Error reading disk usage: {e}")
        return

    # 2. Measure inode usage
    total_inodes = 0
    used_inodes = 0
    free_inodes = 0
    has_inodes = False

    if hasattr(os, "statvfs"):
        try:
            stat = os.statvfs(config.STATE_DIR)
            total_inodes = stat.f_files
            free_inodes = stat.f_ffree
            used_inodes = total_inodes - free_inodes
            has_inodes = True
        except Exception as e:
            logger.error(f"Error reading inode usage: {e}")

    # 3. Read and append to app_state.json
    app_state_file = config.STATE_DIR / "app_state.json"
    history = _read_json_sync(app_state_file) or []

    now_str = datetime.now(UTC).isoformat()
    record: dict[str, Any] = {
        "timestamp": now_str,
        "used_bytes": used_bytes,
        "total_bytes": total_bytes,
    }
    if has_inodes:
        record["used_inodes"] = used_inodes
        record["total_inodes"] = total_inodes

    history.append(record)

    try:
        _write_json_sync(app_state_file, history)
    except Exception as e:
        logger.error(f"Error writing app state history: {e}")
        return

    # 4. Perform rate and exhaustion calculations
    bytes_pct = (free_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0
    logger.info(
        f"Disk space: {used_bytes / (1024 * 1024):.1f} MB used / "
        f"{total_bytes / (1024 * 1024):.1f} MB total ({bytes_pct:.1f}% free)"
    )
    if has_inodes:
        inodes_pct = (free_inodes / total_inodes * 100.0) if total_inodes > 0 else 0.0
        logger.info(f"Inodes: {used_inodes} used / {total_inodes} total ({inodes_pct:.1f}% free)")

    if len(history) < 2:
        logger.debug("Estimate: Not enough data (requires at least 2 startup records)")
        return

    try:
        oldest = history[0]
        newest = history[-1]

        oldest_dt = datetime.fromisoformat(oldest["timestamp"])
        newest_dt = datetime.fromisoformat(newest["timestamp"])

        delta_seconds = (newest_dt - oldest_dt).total_seconds()
        if delta_seconds < MIN_TIME_DELTA_SECONDS:
            logger.info("Estimate: Not enough data (startup records span less than 1 hour)")
            return

        delta_days = delta_seconds / SECONDS_PER_DAY

        bytes_rate = (newest["used_bytes"] - oldest["used_bytes"]) / delta_days

        inodes_rate = 0.0
        if has_inodes and "used_inodes" in oldest and "used_inodes" in newest:
            inodes_rate = (newest["used_inodes"] - oldest["used_inodes"]) / delta_days

        days_to_bytes_exhaustion = float("inf")
        if bytes_rate > 0:
            days_to_bytes_exhaustion = (newest["total_bytes"] - newest["used_bytes"]) / bytes_rate

        days_to_inodes_exhaustion = float("inf")
        if has_inodes and inodes_rate > 0:
            days_to_inodes_exhaustion = (newest["total_inodes"] - newest["used_inodes"]) / inodes_rate

        min_days = min(days_to_bytes_exhaustion, days_to_inodes_exhaustion)

        if min_days == float("inf"):
            logger.info("Estimate: No growth in disk space or inode usage detected.")
        else:
            months = max(0.0, min_days / DAYS_PER_MONTH)
            resource_type = "inodes" if days_to_inodes_exhaustion < days_to_bytes_exhaustion else "disk space"
            logger.info(
                f"Estimate: Approximately {months:.2f} months until {resource_type} exhaustion "
                "(based on startup trends)."
            )
            logger.info(
                "disk_exhaustion_estimate",
                extra={
                    "months_until_exhaustion": months,
                    "limiting_resource": resource_type,
                    "bytes_rate_per_day": bytes_rate,
                    "inodes_rate_per_day": inodes_rate,
                },
            )
    except Exception as e:
        logger.error(f"Error calculating exhaustion estimate: {e}")
