"""Abstract interface for lead exporters (PRD Section 9.6).

`app.py` (Phase 8) depends only on this interface, not on any concrete
implementation, matching the same Dependency Inversion pattern already
established for `BaseAuditor` (Phase 3) and `BaseScreenshotEngine`
(Phase 4).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from domain.models import Lead


class BaseExporter(ABC):
    """Interface for exporting a list of leads to a deliverable file."""

    @abstractmethod
    def export(self, leads: list[Lead], output_path: Path) -> Path:
        """Export the given leads to `output_path`.

        Args:
            leads: The leads to export (business + audit + screenshot +
                draft data, per `domain.models.Lead`).
            output_path: Where to save the exported file.

        Returns:
            `output_path` on success.

        Raises:
            ExportError: If the export cannot be completed.
        """
        raise NotImplementedError
