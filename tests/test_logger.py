"""Test logging configuration."""

import logging
from unittest.mock import patch

from app.lib.logger import get_logger


def test_get_logger_returns_same_logger_for_same_name() -> None:
    """get_logger returns same logger instance for same name."""
    logger1 = get_logger("test")
    logger2 = get_logger("test")
    assert logger1 is logger2
    assert logger1.name == "test"


def test_get_logger_different_names() -> None:
    """Different names return different logger instances."""
    logger1 = get_logger("test1")
    logger2 = get_logger("test2")
    assert logger1 is not logger2
    assert logger1.name == "test1"
    assert logger2.name == "test2"


def test_logger_has_json_formatter() -> None:
    """Logger handler uses JsonFormatter."""
    logger = get_logger("test_json")
    assert len(logger.handlers) == 1
    handler = logger.handlers[0]
    formatter = handler.formatter
    assert formatter is not None
    assert "JsonFormatter" in formatter.__class__.__name__


def test_logger_formatter_rename_fields() -> None:
    """JsonFormatter uses rename_fields asctime->timestamp, levelname->level."""
    with patch("app.lib.logger.JsonFormatter") as mock_formatter:
        mock_formatter.reset_mock()
        logger = logging.getLogger("test_rename")
        logger.handlers.clear()

        logger = get_logger("test_rename")
        mock_formatter.assert_called_once()
        call_args = mock_formatter.call_args
        assert "rename_fields" in call_args[1]
        rename_fields = call_args[1]["rename_fields"]
        assert rename_fields == {"asctime": "timestamp", "levelname": "level"}


def test_logger_outputs_json(caplog) -> None:
    """Logger outputs JSON format with renamed fields."""
    logger = get_logger("test_output")
    with caplog.at_level(logging.INFO):
        logger.info("test message", extra={"custom": "value"})

    assert len(caplog.records) == 1
    record = caplog.records[0]
    assert record.message == "test message"
    assert record.custom == "value"


def test_logger_singleton_handler() -> None:
    """Adding multiple handlers is prevented."""
    logger = get_logger("test_singleton")
    original_handlers = logger.handlers[:]
    logger2 = get_logger("test_singleton")
    assert logger is logger2
    assert logger.handlers == original_handlers


def test_logger_level() -> None:
    """Logger level is set to INFO."""
    logger = get_logger("test_level")
    assert logger.level == logging.INFO
