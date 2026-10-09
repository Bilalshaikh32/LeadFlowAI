"""Abstract interface for business-search ("Places") providers.

`app.py` depends only on this interface, matching the same Dependency
Inversion pattern established for `BaseAuditor`, `BaseScreenshotEngine`,
`BaseExporter`, and `BaseAIProvider`. This lets LeadFlow AI swap the
underlying places data source (Google Places API, Open Places API, ...)
via configuration (`PLACES_PROVIDER`) without touching any other module.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from domain.models import Business, RunConfig


class BasePlacesClient(ABC):
    """Interface for searching businesses by keyword and location."""

    @abstractmethod
    def search_businesses(self, config: RunConfig) -> list[Business]:
        """Search for businesses matching the given run configuration.

        Args:
            config: Search parameters (keyword, location, max_results, etc).

        Returns:
            A list of `Business` domain objects, capped at
            `config.max_results`.
        """
        raise NotImplementedError
