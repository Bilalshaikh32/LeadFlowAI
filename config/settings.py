"""Application configuration loaded and validated from environment variables.

This module is the single source of truth for all runtime configuration
(PRD Section 3 — Configuration management, Section 5.2 — Environment
Variables). No other module should read `os.environ` directly; everything
goes through `get_settings()`.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.exceptions import ConfigError


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables / .env.

    Attributes:
        places_provider: Which business-search provider to use — "openplaces"
            (default; free, no billing account, covers 19 countries) or
            "google" (requires a billed Google Cloud project). See
            `api/base.py`, `api/open_places_client.py`, `api/places_client.py`.
        google_places_api_key: API key for the Google Places API (New).
            Required only when `places_provider="google"`.
        open_places_api_key: API key for the Open Places API
            (https://openplacesapi.com). Required only when
            `places_provider="openplaces"` (the default). Free, no card.
        anthropic_api_key: API key for the Anthropic Claude API.
        log_level: Logging verbosity (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        request_timeout_seconds: Timeout applied to all outbound HTTP requests.
        places_rate_limit_per_sec: Max Google Places API requests per second.
        max_concurrent_requests: Max parallel workers for the audit/screenshot
            stage (PRD Section 9.1 — bounded via ThreadPoolExecutor).
        max_leads_per_run: Hard cap on leads processed in a single run
            (PRD Section 7.1 — enforced in code, not just the UI).
        max_response_size_mb: Max size (MB) accepted for any fetched web page
            (PRD Section 16.2 — resource exhaustion protection).
        screenshot_retention_days: Days before old screenshots may be purged.
        user_agent: User-Agent header sent with every outbound HTTP request
            (scraper/fetcher.py and any other HTTP client), so LeadFlow AI
            identifies itself honestly rather than spoofing a browser.
        retry_attempts: Max attempts for tenacity-based retry/backoff,
            shared across api/, scraper/, and ai/ in later phases (PRD
            Section 3 — Retry mechanisms).
        retry_multiplier: Base multiplier (seconds) for tenacity exponential
            backoff between retry attempts.
        retry_max_wait: Ceiling (seconds) on the backoff wait between retry
            attempts, regardless of how high the exponential multiplier grows.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    places_provider: str = Field(default="openplaces")
    google_places_api_key: str | None = Field(default=None)
    open_places_api_key: str | None = Field(default=None)
    anthropic_api_key: str = Field(..., min_length=1)
    log_level: str = Field(default="INFO")
    request_timeout_seconds: int = Field(default=10, gt=0)
    places_rate_limit_per_sec: float = Field(default=2.0, gt=0)
    max_concurrent_requests: int = Field(default=5, gt=0, le=20)
    max_leads_per_run: int = Field(default=100, gt=0, le=1000)
    max_response_size_mb: int = Field(default=5, gt=0)
    screenshot_retention_days: int = Field(default=30, gt=0)
    user_agent: str = Field(default="LeadFlowAI/1.0 (+https://github.com/leadflowai)", min_length=1)
    retry_attempts: int = Field(default=3, gt=0, le=10)
    retry_multiplier: float = Field(default=1.0, gt=0)
    retry_max_wait: float = Field(default=30.0, gt=0)

    @field_validator("places_provider")
    @classmethod
    def validate_places_provider(cls, value: str) -> str:
        """Ensure places_provider is one of the two supported providers.

        Args:
            value: Raw places_provider string from the environment.

        Returns:
            The validated, lower-cased provider name.

        Raises:
            ValueError: If value is not "openplaces" or "google".
        """
        allowed = {"openplaces", "google"}
        normalized = value.lower()
        if normalized not in allowed:
            raise ValueError(f"places_provider must be one of {allowed}, got {value!r}")
        return normalized

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Ensure log_level is one of the standard logging levels.

        Args:
            value: Raw log level string from the environment.

        Returns:
            The validated, upper-cased log level string.

        Raises:
            ValueError: If value is not a recognized logging level name.
        """
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        normalized = value.upper()
        if normalized not in allowed:
            raise ValueError(f"log_level must be one of {allowed}, got {value!r}")
        return normalized


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load, validate, and cache application settings.

    Cached with `lru_cache` so settings are parsed/validated once per
    process rather than on every call site.

    Returns:
        A validated `Settings` instance.

    Raises:
        ConfigError: If required environment variables are missing or any
            field fails validation.
    """
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        raise ConfigError(f"Invalid or missing configuration: {exc}") from exc
