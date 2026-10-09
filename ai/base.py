"""Abstract interface for AI outreach draft providers (PRD Section 9.6).

`app.py` (Phase 8) depends only on this interface, matching the same
Dependency Inversion pattern established for `BaseAuditor`,
`BaseScreenshotEngine`, and `BaseExporter`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.models import AuditResult, Business, OutreachDraft


class BaseAIProvider(ABC):
    """Interface for generating a personalized outreach draft."""

    @abstractmethod
    def generate_outreach(self, business: Business, audit: AuditResult) -> OutreachDraft:
        """Generate a personalized outreach draft for a business.

        Args:
            business: The business to draft outreach for.
            audit: Website audit findings to use as talking points.

        Returns:
            An `OutreachDraft` with subject, body (including the
            compliance footer), and generation timestamp.

        Raises:
            AIGenerationError: If the draft cannot be generated.
        """
        raise NotImplementedError
