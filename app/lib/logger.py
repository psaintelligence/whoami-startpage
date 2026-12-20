import logging

from pythonjsonlogger.json import JsonFormatter

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_RENAME = {"asctime": "timestamp", "levelname": "level"}


def get_logger(name: str = "wsp") -> logging.Logger:
    logger = logging.getLogger(name)
    prefix = name.split(".")[0]
    base_logger = logging.getLogger(prefix)
    if not base_logger.handlers:
        base_logger.setLevel(logging.INFO)
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter(fmt=_FORMAT, rename_fields=_RENAME))
        base_logger.addHandler(handler)
    return logger
