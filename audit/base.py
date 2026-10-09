"""Abstract interface for website auditors (PRD Section 9.6).

`app.py` (Phase 8) depends only on this interface, not on any concrete
implementation — this is what makes Open/Closed and Dependency Inversion
real rather than a stated-but-unenforced aspiration (PRD Section 8).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.models import AuditResult


class BaseAuditor(ABC):
    """Interface for auditing a website given its already-fetched HTML.

    Implementations MUST NOT perform any network I/O — all fetching goes
    through `scraper/fetcher.py`, called by the orchestration layer, which
    passes the resulting HTML in here (PRD Section 16.1 — single choke
    point for outbound requests).
    """

    @abstractmethod
    def audit(self, url: str, html: str) -> AuditResult:
        """Audit a website's HTML and produce a scored result.

        Args:
            url: The URL the HTML was fetched from (used to determine
                `has_https`, and included in the result for traceability).
            html: Already-fetched HTML content to audit.

        Returns:
            An `AuditResult` with individual check outcomes and a
            weighted score.
        """
        raise NotImplementedError
