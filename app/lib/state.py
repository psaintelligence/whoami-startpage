import asyncio
import contextlib
import hashlib
import ipaddress
import json
import os
import shutil
import tempfile
import time
import weakref
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hlid import HLID

from app.lib import config
from app.lib.logger import get_logger

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX platforms
    fcntl = None  # type: ignore[assignment]

logger = get_logger("wsp.state")

# Hardcoded limit constants
MAX_VISITS_LIMIT = 1000
MAX_FINGERPRINTS_LIMIT = 20
MAX_THUMBMARK_MAPPING_LIMIT = 1000
MIN_THUMBMARK_HASH_LEN = 4
MAX_THUMBMARK_HASH_LEN = 128
MAX_STARTUP_HEALTH_RECORDS = 1000

# Fixed lock bucket count for cross-process flock serialization
_FLOCK_BUCKETS = 64

# Partitioned subdirectories eligible for TTL pruning (excludes app_state.json and .locks/)
_PRUNABLE_SUBDIRS = ("cookie", "ip", "thumbprintjs")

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


@contextlib.contextmanager
def _process_file_lock(path: Path) -> Iterator[None]:
    """Acquire a cross-process flock using a fixed 64-bucket lock pool under STATE_DIR/.locks."""
    if fcntl is None:
        yield
        return
    bucket = hashlib.blake2b(str(path.resolve()).encode("utf-8"), digest_size=1).digest()[0] % _FLOCK_BUCKETS
    lock_dir = config.STATE_DIR / ".locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / f"{bucket:02x}.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _ensure_within_state_dir(path: Path) -> Path:
    """Verify that a resolved path stays strictly inside STATE_DIR."""
    state_root = config.STATE_DIR.resolve()
    resolved = path.resolve()
    if not resolved.is_relative_to(state_root):
        raise ValueError(f"Path escapes STATE_DIR: {resolved}")
    return resolved


def _ensure_list(data: Any) -> list[Any]:
    """Return data when it is already a list, otherwise an empty list."""
    return data if isinstance(data, list) else []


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


def _append_capped_json_sync(path: Path, item: Any, max_items: int) -> None:
    """Read, append, cap, and atomically rewrite a JSON list under a cross-process lock."""
    with _process_file_lock(path):
        items = _ensure_list(_read_json_sync(path))
        items.append(item)
        if len(items) > max_items:
            items = items[-max_items:]
        _write_json_sync(path, items)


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
    if not config.STATE_ENABLED:
        return
    cookie_dir = get_cookie_dir(hl)
    visits_file = cookie_dir / "visits.json"

    lock = await get_file_lock(visits_file)
    async with lock:
        try:
            await asyncio.to_thread(
                _append_capped_json_sync, visits_file, datetime.now(UTC).isoformat(), MAX_VISITS_LIMIT
            )
        except OSError as exc:
            logger.warning("state_write_failed", extra={"path": str(visits_file), "error": str(exc)})


async def add_fingerprint_data(hl: HLID, payload_type: str, data: dict[str, Any]) -> None:
    """Record client fingerprint payload for a given HLID, keeping up to last 20."""
    if not config.STATE_ENABLED:
        return
    cookie_dir = get_cookie_dir(hl)
    fingerprints_file = cookie_dir / "fingerprints.json"
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "type": payload_type,
        "data": data,
    }

    lock = await get_file_lock(fingerprints_file)
    async with lock:
        try:
            await asyncio.to_thread(_append_capped_json_sync, fingerprints_file, record, MAX_FINGERPRINTS_LIMIT)
        except OSError as exc:
            logger.warning("state_write_failed", extra={"path": str(fingerprints_file), "error": str(exc)})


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
    if not config.STATE_ENABLED or not ip:
        return
    try:
        ipaddress.ip_address(ip.strip())
    except ValueError:
        return

    ip_file = get_ip_file(ip)
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "cookie": cookie,
        "fingerprint": fingerprint,
    }
    lock = await get_file_lock(ip_file)
    async with lock:
        try:
            await asyncio.to_thread(_append_capped_json_sync, ip_file, record, MAX_VISITS_LIMIT)
        except OSError as exc:
            logger.warning("state_write_failed", extra={"path": str(ip_file), "error": str(exc)})


async def add_thumbmark_visit(thumbmark_hash: str, cookie: str) -> None:
    """Record a visit associated with a ThumbmarkJS hash, keeping last 1000."""
    if not config.STATE_ENABLED or not thumbmark_hash or not cookie:
        return
    thumbmark_hash = "".join(c for c in thumbmark_hash if c.isalnum() or c in ("-", "_")).strip()
    cookie = "".join(c for c in cookie if c.isalnum() or c in ("-", "_")).strip()

    if len(thumbmark_hash) < MIN_THUMBMARK_HASH_LEN or len(thumbmark_hash) > MAX_THUMBMARK_HASH_LEN:
        return

    first_two = thumbmark_hash[:2]
    second_two = thumbmark_hash[2:4]

    mapping_file = _ensure_within_state_dir(
        config.STATE_DIR / "thumbprintjs" / first_two / second_two / f"{thumbmark_hash}-visits.json"
    )
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "fingerprint": thumbmark_hash,
        "cookie": cookie,
    }

    lock = await get_file_lock(mapping_file)
    async with lock:
        try:
            await asyncio.to_thread(_append_capped_json_sync, mapping_file, record, MAX_THUMBMARK_MAPPING_LIMIT)
        except OSError as exc:
            logger.warning("state_write_failed", extra={"path": str(mapping_file), "error": str(exc)})


def prune_old_state(retention_days: int | None = None) -> int:
    """Remove partitioned JSON state files older than retention_days and clean empty dirs.

    Never removes app_state.json or .locks/. Returns the count of deleted files.
    """
    days = config.STATE_RETENTION_DAYS if retention_days is None else retention_days
    if not config.STATE_ENABLED or days <= 0 or not config.STATE_DIR.exists():
        return 0

    cutoff = time.time() - (days * SECONDS_PER_DAY)
    removed = 0

    for subdir_name in _PRUNABLE_SUBDIRS:
        root = config.STATE_DIR / subdir_name
        if not root.exists():
            continue
        for dirpath, _dirnames, filenames in os.walk(root, topdown=False):
            current = Path(dirpath)
            for fname in filenames:
                if not fname.endswith(".json"):
                    continue
                fpath = current / fname
                try:
                    if fpath.stat().st_mtime < cutoff:
                        fpath.unlink()
                        removed += 1
                except OSError as exc:
                    logger.warning("state_prune_error", extra={"path": str(fpath), "error": str(exc)})
            with contextlib.suppress(OSError):
                current.rmdir()

    if removed > 0:
        logger.info("state_pruned", extra={"removed_files": removed, "retention_days": days})
    return removed


def record_startup_health() -> None:
    """Measure disk space and inode usage, save to app_state.json, and log rate-to-exhaustion report."""
    if not config.STATE_ENABLED:
        logger.info("state_disabled", extra={"detail": "STATE_ENABLED=false; skipping JSON state persistence"})
        return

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

    # 3. Read and append to app_state.json under cross-process lock
    app_state_file = config.STATE_DIR / "app_state.json"
    now_str = datetime.now(UTC).isoformat()
    record: dict[str, Any] = {
        "timestamp": now_str,
        "used_bytes": used_bytes,
        "total_bytes": total_bytes,
    }
    if has_inodes:
        record["used_inodes"] = used_inodes
        record["total_inodes"] = total_inodes

    try:
        with _process_file_lock(app_state_file):
            history = _ensure_list(_read_json_sync(app_state_file))
            history.append(record)
            if len(history) > MAX_STARTUP_HEALTH_RECORDS:
                history = [history[0], *history[-(MAX_STARTUP_HEALTH_RECORDS - 1) :]]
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
