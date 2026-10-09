"""Abstract interface for screenshot engines (PRD Section 9.6).

`app.py` (Phase 8) depends only on this interface, not on any concrete
implementation, matching the same Dependency Inversion pattern already
established for `BaseAuditor` (Phase 3).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class BaseScreenshotEngine(ABC):
    """Interface for capturing a full-page screenshot of a URL."""

    @abstractmethod
    def capture(self, url: str, output_path: Path) -> Path | None:
        """Capture a full-page screenshot of `url`, saving to `output_path`.

        Args:
            url: The URL to screenshot.
            output_path: Where to save the PNG screenshot.

        Returns:
            `output_path` on success.

        Raises:
            ScreenshotError: If the screenshot cannot be captured.
        """
        raise NotImplementedError
