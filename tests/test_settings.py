"""Tests for config.settings."""

from __future__ import annotations

import pytest

from config.settings import Settings, get_settings
from domain.exceptions import ConfigError


def test_settings_loads_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings should load valid values from environment variables."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-places-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.google_places_api_key == "test-places-key"
    assert settings.anthropic_api_key == "test-anthropic-key"
    assert settings.log_level == "DEBUG"  # normalized to upper-case
    assert settings.max_leads_per_run == 100  # default applied


def test_settings_new_fields_have_sensible_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """USER_AGENT and retry settings should have working defaults when unset."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.user_agent == "LeadFlowAI/1.0 (+https://github.com/leadflowai)"
    assert settings.retry_attempts == 3
    assert settings.retry_multiplier == 1.0
    assert settings.retry_max_wait == 30.0


def test_settings_new_fields_are_overridable(monkeypatch: pytest.MonkeyPatch) -> None:
    """USER_AGENT and retry settings should be overridable via environment variables."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("USER_AGENT", "CustomBot/2.0")
    monkeypatch.setenv("RETRY_ATTEMPTS", "5")
    monkeypatch.setenv("RETRY_MULTIPLIER", "2.5")
    monkeypatch.setenv("RETRY_MAX_WAIT", "60")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.user_agent == "CustomBot/2.0"
    assert settings.retry_attempts == 5
    assert settings.retry_multiplier == 2.5
    assert settings.retry_max_wait == 60.0


def test_settings_rejects_zero_retry_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    """retry_attempts must be greater than zero."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("RETRY_ATTEMPTS", "0")

    with pytest.raises(Exception):  # pydantic.ValidationError
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_rejects_invalid_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unrecognized log level string should fail validation."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("LOG_LEVEL", "NOT_A_LEVEL")

    with pytest.raises(Exception):  # pydantic.ValidationError
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_rejects_out_of_range_max_concurrent_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """max_concurrent_requests above the allowed ceiling should fail validation."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setenv("MAX_CONCURRENT_REQUESTS", "999")

    with pytest.raises(Exception):  # pydantic.ValidationError
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_get_settings_raises_config_error_when_required_vars_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """get_settings() must wrap validation failures in ConfigError."""
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    get_settings.cache_clear()

    with pytest.raises(ConfigError):
        get_settings()

    get_settings.cache_clear()


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repeated calls to get_settings() must return the same cached instance."""
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    get_settings.cache_clear()

    first = get_settings()
    second = get_settings()

    assert first is second
    get_settings.cache_clear()
