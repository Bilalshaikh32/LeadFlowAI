"""Custom exception hierarchy for LeadFlow AI.

Every external call site in the application must raise (or wrap failures
in) one of these types, per PRD Section 9.5. `app.py`'s orchestration loop
catches `LeadFlowError` per-lead so one failure never stops a whole batch.
"""

from __future__ import annotations


class LeadFlowError(Exception):
    """Base class for all LeadFlow AI application errors."""


class ConfigError(LeadFlowError):
    """Raised when application configuration is missing or invalid."""


class PlacesAPIError(LeadFlowError):
    """Raised when the Google Places API returns an error or unexpected response."""


class FetchError(LeadFlowError):
    """Raised when fetching a website fails (network, timeout, size limit)."""


class SSRFBlockedError(FetchError):
    """Raised when a fetch target is blocked by SSRF protections.

    Subclasses FetchError (not LeadFlowError directly) so callers can
    choose to catch SSRF blocks specifically, or all fetch failures
    generically, per PRD Section 16.1.
    """


class AuditError(LeadFlowError):
    """Raised when a website audit cannot be completed."""


class ScreenshotError(LeadFlowError):
    """Raised when screenshot capture fails."""


class AIGenerationError(LeadFlowError):
    """Raised when AI outreach draft generation fails."""


class ExportError(LeadFlowError):
    """Raised when exporting leads to Excel fails."""
