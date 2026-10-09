"""Tests for config.logging_config."""

from __future__ import annotations

import logging

import pytest

from config import logging_config


@pytest.fixture(autouse=True)
def _reset_logging_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate each test: run in a temp dir and reset the module-level flag.

    Prevents tests from writing into the real project's data/logs
    directory and from interfering with each other via the `_configured`
    singleton guard.
    """
    monkeypatch.chdir(tmp_path)
    logging_config._configured = False
    yield
    logging_config._configured = False


def test_configure_logging_sets_root_level() -> None:
    """configure_logging should set the root logger to the requested level."""
    logging_config.configure_logging("DEBUG")

    assert logging.getLogger().level == logging.DEBUG


def test_configure_logging_creates_log_file() -> None:
    """configure_logging should create the log directory and file handler target."""
    logging_config.configure_logging("INFO")

    assert logging_config._LOG_DIR.exists()


def test_configure_logging_rejects_invalid_level() -> None:
    """An unrecognized level name should raise ValueError."""
    with pytest.raises(ValueError):
        logging_config.configure_logging("NOT_A_LEVEL")


def test_configure_logging_is_idempotent() -> None:
    """Calling configure_logging twice must not duplicate handlers."""
    logging_config.configure_logging("INFO")
    handler_count_after_first = len(logging.getLogger().handlers)

    logging_config.configure_logging("INFO")
    handler_count_after_second = len(logging.getLogger().handlers)

    assert handler_count_after_first == handler_count_after_second


def test_get_logger_returns_logger_bound_to_name() -> None:
    """get_logger should return a Logger with the requested name."""
    logger = logging_config.get_logger("test.module")

    assert isinstance(logger, logging.Logger)
    assert logger.name == "test.module"
