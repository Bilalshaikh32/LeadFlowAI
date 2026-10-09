"""Tests for domain.exceptions.

These tests verify the inheritance shape of the exception hierarchy,
since that shape is load-bearing: app.py's orchestration loop depends on
`LeadFlowError` (and `FetchError` for SSRFBlockedError) catching every
subclass correctly.
"""

from __future__ import annotations

from domain.exceptions import (
    AIGenerationError,
    AuditError,
    ConfigError,
    ExportError,
    FetchError,
    LeadFlowError,
    PlacesAPIError,
    ScreenshotError,
    SSRFBlockedError,
)


def test_all_exceptions_inherit_from_leadflow_error() -> None:
    """Every custom exception must be catchable as LeadFlowError."""
    subclasses = [
        ConfigError,
        PlacesAPIError,
        FetchError,
        SSRFBlockedError,
        AuditError,
        ScreenshotError,
        AIGenerationError,
        ExportError,
    ]
    for exc_type in subclasses:
        assert issubclass(exc_type, LeadFlowError)


def test_ssrf_blocked_error_is_also_a_fetch_error() -> None:
    """SSRFBlockedError should be catchable specifically as FetchError too."""
    assert issubclass(SSRFBlockedError, FetchError)


def test_leadflow_error_is_a_real_exception() -> None:
    """LeadFlowError itself must behave like a normal Python exception."""
    try:
        raise LeadFlowError("boom")
    except Exception as exc:  # noqa: BLE001 - intentional broad catch in test
        assert str(exc) == "boom"
    else:
        raise AssertionError("LeadFlowError was not raised/caught as expected")
