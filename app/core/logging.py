"""Application logging: log/log.txt, up to five 1 MiB archives."""

import logging
import os
from logging.config import dictConfig
from logging.handlers import RotatingFileHandler
from pathlib import Path

TRACE = 5
LOG_FILE = Path(__file__).resolve().parents[2] / "log" / "log.txt"


def archive_name(filename: str) -> str:
    base, number = filename.rsplit(".", 1)
    return f"{base.removesuffix('.txt')}.{number}.txt"


def rotating_file_handler(filename=LOG_FILE, maxBytes=1024 * 1024, backupCount=5):
    Path(filename).parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        filename, maxBytes=maxBytes, backupCount=backupCount, encoding="utf-8",
    )
    handler.namer = archive_name
    return handler


def configure_logging():
    logging.addLevelName(TRACE, "TRACE")
    dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
        },
        "handlers": {
            "file": {"()": rotating_file_handler, "formatter": "default"},
            "console": {"class": "logging.StreamHandler", "formatter": "default"},
        },
        "root": {"level": "INFO", "handlers": ["file", "console"]},
        "loggers": {
            "app": {"level": os.getenv("LOG_LEVEL", "INFO").upper()},
            "httpx": {"level": "WARNING"},
        },
    })
