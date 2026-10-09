"""Central logging configuration for LeadFlow AI.

All modules should call `get_logger(__name__)` rather than configuring
logging themselves, so console + rotating file handlers stay consistent
across the whole application (PRD Section 3 — Logging).
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_DIR = Path("data") / "logs"
_LOG_FILE = _LOG_DIR / "leadflow.log"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per log file before rotation
_BACKUP_COUNT = 3
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

_configured = False


def configure_logging(level: str = "INFO") -> None:
    """Configure the root logger with console + rotating file handlers.

    Safe to call multiple times; configuration is only applied once per
    process (guarded by the module-level `_configured` flag) to avoid
    duplicate handlers and duplicated log lines.

    Args:
        level: Logging level name (e.g. "INFO", "DEBUG", "WARNING").

    Raises:
        ValueError: If `level` is not a valid logging level name.
    """
    global _configured
    if _configured:
        return

    numeric_level = logging.getLevelName(level.upper())
    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid log level: {level!r}")

    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(_FORMAT)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        _LOG_FILE, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a module-level logger, configuring logging on first use.

    Args:
        name: Typically `__name__` of the calling module.

    Returns:
        A standard library `Logger` instance bound to `name`.
    """
    if not _configured:
        configure_logging()
    return logging.getLogger(name)
