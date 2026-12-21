"""Test GeoIP lookup, reload, and shutdown lifecycle."""

import os
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import app.lib.geoip
from app.lib.geoip import _asn, _city, _open, close_readers, lookup


def test_open_missing_file() -> None:
    """_open returns None when MMDB file not found."""
    with patch("app.lib.geoip.MMDB_DIR", Path("/nonexistent")):
        result = _open("GeoLite2-City.mmdb")
        assert result is None


def test_open_file_exists() -> None:
    """_open returns Reader when file exists."""
    mock_reader = Mock()
    mock_path = Mock()
    mock_path.exists.return_value = True
    mock_mmdb_dir = MagicMock()
    mock_mmdb_dir.__truediv__.return_value = mock_path
    with (
        patch("app.lib.geoip.MMDB_DIR", mock_mmdb_dir),
        patch("app.lib.geoip.geoip2.database.Reader", return_value=mock_reader),
    ):
        result = _open("GeoLite2-City.mmdb")
        assert result is mock_reader
        mock_mmdb_dir.__truediv__.assert_called_with("GeoLite2-City.mmdb")
        mock_path.exists.assert_called_once()


def test_open_exception() -> None:
    """_open returns None on Reader exception."""
    mock_path = Mock()
    mock_path.exists.return_value = True
    mock_mmdb_dir = MagicMock()
    mock_mmdb_dir.__truediv__.return_value = mock_path
    with (
        patch("app.lib.geoip.MMDB_DIR", mock_mmdb_dir),
        patch("app.lib.geoip.geoip2.database.Reader", side_effect=Exception("error")),
    ):
        result = _open("GeoLite2-City.mmdb")
        assert result is None
        mock_mmdb_dir.__truediv__.assert_called_with("GeoLite2-City.mmdb")
        mock_path.exists.assert_called_once()


def test_lookup_without_databases() -> None:
    """lookup returns empty dict when no databases loaded."""
    with (
        patch("app.lib.geoip._city", return_value=None),
        patch("app.lib.geoip._asn", return_value=None),
    ):
        result = lookup("8.8.8.8")
        assert result == {}


def test_lookup_city_only() -> None:
    """lookup returns city data when only city DB available."""
    mock_city_db = Mock()
    mock_city_rec = Mock()
    mock_city_rec.city.name = "Mountain View"
    mock_city_rec.country.name = "United States"
    mock_city_rec.country.iso_code = "US"
    mock_city_rec.location.latitude = 37.386
    mock_city_rec.location.longitude = -122.083
    mock_city_db.city.return_value = mock_city_rec

    with (
        patch("app.lib.geoip._city", return_value=mock_city_db),
        patch("app.lib.geoip._asn", return_value=None),
    ):
        result = lookup("8.8.8.8")
        assert result["city"] == "Mountain View"
        assert result["country"] == "United States"
        assert result["country_iso"] == "US"
        assert result["latitude"] == 37.386
        assert result["longitude"] == -122.083
        assert "asn" not in result
        assert "isp" not in result


def test_lookup_asn_only() -> None:
    """lookup returns ASN data when only ASN DB available."""
    mock_asn_db = Mock()
    mock_asn_rec = Mock()
    mock_asn_rec.autonomous_system_number = 15169
    mock_asn_rec.autonomous_system_organization = "Google LLC"
    mock_asn_db.asn.return_value = mock_asn_rec

    with (
        patch("app.lib.geoip._city", return_value=None),
        patch("app.lib.geoip._asn", return_value=mock_asn_db),
    ):
        result = lookup("8.8.8.8")
        assert result["asn"] == "AS15169"
        assert result["isp"] == "Google LLC"
        assert "city" not in result


def test_lookup_both_databases() -> None:
    """lookup returns combined city and ASN data."""
    mock_city_db = Mock()
    mock_city_rec = Mock()
    mock_city_rec.city.name = "Mountain View"
    mock_city_rec.country.name = "United States"
    mock_city_rec.country.iso_code = "US"
    mock_city_rec.location.latitude = 37.386
    mock_city_rec.location.longitude = -122.083
    mock_city_db.city.return_value = mock_city_rec

    mock_asn_db = Mock()
    mock_asn_rec = Mock()
    mock_asn_rec.autonomous_system_number = 15169
    mock_asn_rec.autonomous_system_organization = "Google LLC"
    mock_asn_db.asn.return_value = mock_asn_rec

    with (
        patch("app.lib.geoip._city", return_value=mock_city_db),
        patch("app.lib.geoip._asn", return_value=mock_asn_db),
    ):
        result = lookup("8.8.8.8")
        assert result["city"] == "Mountain View"
        assert result["asn"] == "AS15169"
        assert result["isp"] == "Google LLC"


def test_lookup_address_not_found() -> None:
    """lookup handles AddressNotFoundError gracefully."""
    from geoip2.errors import AddressNotFoundError

    mock_city_db = Mock()
    mock_city_db.city.side_effect = AddressNotFoundError("Not found")

    with (
        patch("app.lib.geoip._city", return_value=mock_city_db),
        patch("app.lib.geoip._asn", return_value=None),
    ):
        result = lookup("10.0.0.1")
        assert result == {}


def test_lookup_general_exception_logged() -> None:
    """lookup logs warning on unexpected exception."""
    mock_city_db = Mock()
    mock_city_db.city.side_effect = Exception("DB corrupt")
    with (
        patch("app.lib.geoip._city", return_value=mock_city_db),
        patch("app.lib.geoip._asn", return_value=None),
        patch("app.lib.geoip.logger") as mock_logger,
    ):
        result = lookup("8.8.8.8")
        assert result == {}
        mock_logger.warning.assert_called_once()


def test_city_db_singleton() -> None:
    """_city returns same Reader instance on subsequent calls when file stat unchanged."""
    with patch("app.lib.geoip._open") as mock_open:
        mock_open.return_value = Mock()
        close_readers()
        first = _city()
        second = _city()
        assert first is second
        mock_open.assert_called_once_with("GeoLite2-City.mmdb")


def test_asn_db_singleton() -> None:
    """_asn returns same Reader instance on subsequent calls when file stat unchanged."""
    with patch("app.lib.geoip._open") as mock_open:
        mock_open.return_value = Mock()
        close_readers()
        first = _asn()
        second = _asn()
        assert first is second
        mock_open.assert_called_once_with("GeoLite2-ASN.mmdb")


def test_city_db_reloads_when_file_updated(tmp_path: Path) -> None:
    """_city reloads and closes the previous Reader when mtime or inode changes."""
    mmdb_file = tmp_path / "GeoLite2-City.mmdb"
    mmdb_file.write_bytes(b"v1")

    reader_v1 = Mock()
    reader_v2 = Mock()

    with (
        patch("app.lib.geoip.MMDB_DIR", tmp_path),
        patch("app.lib.geoip._open", side_effect=[reader_v1, reader_v2]) as mock_open,
    ):
        close_readers()
        assert _city() is reader_v1
        # Unchanged file reuses reader_v1
        assert _city() is reader_v1
        assert mock_open.call_count == 1

        # Bump mtime to simulate database refresh
        st = mmdb_file.stat()
        os.utime(mmdb_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))

        assert _city() is reader_v2
        reader_v1.close.assert_called_once()
        assert mock_open.call_count == 2


def test_close_readers_closes_and_clears() -> None:
    """close_readers closes both cached readers and clears module state."""
    city_reader = Mock()
    asn_reader = Mock()
    app.lib.geoip._city_db = city_reader
    app.lib.geoip._asn_db = asn_reader

    close_readers()

    city_reader.close.assert_called_once()
    asn_reader.close.assert_called_once()
    assert app.lib.geoip._city_db is None
    assert app.lib.geoip._asn_db is None


def test_city_db_closes_when_file_removed(tmp_path: Path) -> None:
    """_city closes and clears its cached reader when the MMDB file disappears."""
    mmdb_file = tmp_path / "GeoLite2-City.mmdb"
    mmdb_file.write_bytes(b"v1")
    reader_v1 = Mock()

    with (
        patch("app.lib.geoip.MMDB_DIR", tmp_path),
        patch("app.lib.geoip._open", return_value=reader_v1),
    ):
        close_readers()
        assert _city() is reader_v1
        mmdb_file.unlink()
        assert _city() is None
        reader_v1.close.assert_called_once()


def test_asn_db_reloads_when_file_updated(tmp_path: Path) -> None:
    """_asn reloads and closes the previous Reader when mtime changes."""
    mmdb_file = tmp_path / "GeoLite2-ASN.mmdb"
    mmdb_file.write_bytes(b"v1")
    reader_v1 = Mock()
    reader_v2 = Mock()

    with (
        patch("app.lib.geoip.MMDB_DIR", tmp_path),
        patch("app.lib.geoip._open", side_effect=[reader_v1, reader_v2]) as mock_open,
    ):
        close_readers()
        assert _asn() is reader_v1
        st = mmdb_file.stat()
        os.utime(mmdb_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
        assert _asn() is reader_v2
        reader_v1.close.assert_called_once()
        assert mock_open.call_count == 2
