from typing import Any

import geoip2.database
import geoip2.errors

from app.lib.config import MMDB_DIR
from app.lib.logger import get_logger

logger = get_logger()

CITY_DB_FILENAME = "GeoLite2-City.mmdb"
ASN_DB_FILENAME = "GeoLite2-ASN.mmdb"

_city_db: geoip2.database.Reader | None = None
_city_stat: tuple[int, int] | None = None
_asn_db: geoip2.database.Reader | None = None
_asn_stat: tuple[int, int] | None = None


def _file_stat_key(filename: str) -> tuple[int, int] | None:
    """Return (mtime_ns, inode) for an MMDB file, or None if unavailable."""
    path = MMDB_DIR / filename
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_ino)
    except OSError:
        return None


def _close_reader(reader: geoip2.database.Reader | None) -> None:
    """Close a MaxMind reader cleanly, ignoring errors."""
    if reader is None:
        return
    try:
        reader.close()
    except Exception as exc:
        logger.warning("mmdb_close_failed", extra={"error": str(exc)})


def _open(filename: str) -> geoip2.database.Reader | None:
    path = MMDB_DIR / filename
    if not path.exists():
        logger.warning("mmdb_not_found", extra={"path": str(path)})
        return None
    try:
        return geoip2.database.Reader(str(path))
    except Exception as exc:
        logger.warning("mmdb_open_failed", extra={"path": str(path), "error": str(exc)})
        return None


def _city() -> geoip2.database.Reader | None:
    global _city_db, _city_stat
    current_stat = _file_stat_key(CITY_DB_FILENAME)
    if _city_db is None:
        _city_db = _open(CITY_DB_FILENAME)
        _city_stat = current_stat if _city_db is not None else None
    elif current_stat != _city_stat:
        if current_stat is None:
            _close_reader(_city_db)
            _city_db = None
            _city_stat = None
        else:
            new_db = _open(CITY_DB_FILENAME)
            if new_db is not None:
                _close_reader(_city_db)
                _city_db = new_db
                _city_stat = current_stat
                logger.info("mmdb_reloaded", extra={"mmdb": CITY_DB_FILENAME})
    return _city_db


def _asn() -> geoip2.database.Reader | None:
    global _asn_db, _asn_stat
    current_stat = _file_stat_key(ASN_DB_FILENAME)
    if _asn_db is None:
        _asn_db = _open(ASN_DB_FILENAME)
        _asn_stat = current_stat if _asn_db is not None else None
    elif current_stat != _asn_stat:
        if current_stat is None:
            _close_reader(_asn_db)
            _asn_db = None
            _asn_stat = None
        else:
            new_db = _open(ASN_DB_FILENAME)
            if new_db is not None:
                _close_reader(_asn_db)
                _asn_db = new_db
                _asn_stat = current_stat
                logger.info("mmdb_reloaded", extra={"mmdb": ASN_DB_FILENAME})
    return _asn_db


def close_readers() -> None:
    """Close and clear all cached MaxMind readers (called on application shutdown)."""
    global _city_db, _city_stat, _asn_db, _asn_stat
    _close_reader(_city_db)
    _close_reader(_asn_db)
    _city_db = None
    _city_stat = None
    _asn_db = None
    _asn_stat = None


def lookup(ip: str) -> dict[str, Any]:
    result: dict[str, Any] = {}

    try:
        db = _city()
        if db:
            rec = db.city(ip)
            result["city"] = rec.city.name
            result["country"] = rec.country.name
            result["country_iso"] = rec.country.iso_code
            result["latitude"] = rec.location.latitude
            result["longitude"] = rec.location.longitude
    except geoip2.errors.AddressNotFoundError:
        pass
    except Exception as exc:
        logger.warning("geoip_city_error", extra={"ip": ip, "error": str(exc)})

    try:
        db = _asn()
        if db:
            rec = db.asn(ip)
            result["asn"] = f"AS{rec.autonomous_system_number}"
            result["isp"] = rec.autonomous_system_organization
    except geoip2.errors.AddressNotFoundError:
        pass
    except Exception as exc:
        logger.warning("geoip_asn_error", extra={"ip": ip, "error": str(exc)})

    return result
