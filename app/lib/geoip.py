import geoip2.database
import geoip2.errors

from app.lib.config import MMDB_DIR
from app.lib.logger import get_logger

logger = get_logger()

_city_db: geoip2.database.Reader | None = None
_asn_db: geoip2.database.Reader | None = None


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


CITY_DB_FILENAME = "GeoLite2-City.mmdb"
ASN_DB_FILENAME = "GeoLite2-ASN.mmdb"


def _city() -> geoip2.database.Reader | None:
    global _city_db
    if _city_db is None:
        _city_db = _open(CITY_DB_FILENAME)
    return _city_db


def _asn() -> geoip2.database.Reader | None:
    global _asn_db
    if _asn_db is None:
        _asn_db = _open(ASN_DB_FILENAME)
    return _asn_db


def lookup(ip: str) -> dict:
    result: dict = {}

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
