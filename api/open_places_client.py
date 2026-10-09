"""Client for the Open Places API (https://openplacesapi.com), an
Overture-Places-backed alternative to the Google Places API that requires
no credit card / billing account — only a free API key.

This exists because `PlacesClient` (Google Places API (New)) requires a
billed Google Cloud project, which some users cannot set up (e.g. Google
Cloud billing verification failures unrelated to the user's account). Both
clients implement `BasePlacesClient`, so `app.py` can select between them
purely via the `PLACES_PROVIDER` setting.

Coverage: Open Places API currently covers 19 countries/territories (see
https://openplacesapi.com/coverage) — mostly North America, Western
Europe, and parts of East/Southeast Asia. It does NOT cover Pakistan or
most of South Asia. If your target market falls outside its coverage,
use `PLACES_PROVIDER=google` instead.

Unlike Google Places (New), Open Places API is a pure proximity search:
it takes a coordinate + radius, not a free-text location string. So this
client geocodes `RunConfig.location` (e.g. "Austin, Texas") to a
lat/lon via OpenStreetMap's free Nominatim geocoder before calling
Open Places API.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from api.base import BasePlacesClient
from config.logging_config import get_logger
from config.settings import Settings, get_settings
from domain.exceptions import ConfigError, PlacesAPIError
from domain.models import Business, RunConfig

logger = get_logger(__name__)

_GEOCODE_URL = "https://nominatim.openstreetmap.org/search"
_PLACES_URL = "https://api.openplacesapi.com/v1/places"

_METERS_PER_MILE = 1609.34
_MAX_RADIUS_MI = 50  # Open Places API hard ceiling per request
_MAX_PAGE_SIZE = 50  # Open Places API practical page size

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _is_retryable_error(exc: BaseException) -> bool:
    """Decide whether a request exception represents a transient failure.

    Args:
        exc: The exception raised by the failed request attempt.

    Returns:
        True if the request should be retried, False otherwise.
    """
    if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code in _RETRYABLE_STATUS_CODES
    return False


class OpenPlacesClient(BasePlacesClient):
    """Wraps geocoding (Nominatim) + business search (Open Places API).

    No billing account required — only a free Open Places API key
    (`OPEN_PLACES_API_KEY`). `requests.Session` is injectable for testing.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        session: requests.Session | None = None,
    ) -> None:
        """Initialize the client.

        Args:
            settings: Validated application settings. Defaults to
                `get_settings()` if not provided.
            session: A `requests.Session` to use for HTTP calls. Injectable
                for testing; defaults to a new `requests.Session()`.

        Raises:
            ConfigError: If `open_places_api_key` is not set.
        """
        self._settings = settings or get_settings()
        if not self._settings.open_places_api_key:
            raise ConfigError(
                "OPEN_PLACES_API_KEY is required when PLACES_PROVIDER=openplaces "
                "(the default). Get a free key at https://app.openplacesapi.com/signup "
                "— no credit card needed. Or set PLACES_PROVIDER=google if you have "
                "Google Cloud billing set up instead."
            )
        self._api_key: str = self._settings.open_places_api_key
        self._session = session or requests.Session()
        self._geocode_cache: dict[str, tuple[float, float]] = {}
        self._last_request_time: float | None = None

    def search_businesses(self, config: RunConfig) -> list[Business]:
        """Search for businesses matching the given run configuration.

        Geocodes `config.location` once, then pages through Open Places
        API results until `config.max_results` businesses are collected
        or no further pages are available.

        Args:
            config: Search parameters (keyword, location, max_results, etc).

        Returns:
            A list of `Business` domain objects, capped at
            `config.max_results`.

        Raises:
            PlacesAPIError: If geocoding or the places search fails, or
                the response cannot be parsed, after retries are exhausted.
        """
        lat, lon = self._geocode(config.location)
        radius_mi = min(config.radius_m / _METERS_PER_MILE, _MAX_RADIUS_MI)

        collected: list[dict[str, Any]] = []
        offset = 0

        while len(collected) < config.max_results:
            remaining = config.max_results - len(collected)
            page_limit = min(_MAX_PAGE_SIZE, remaining)
            params: dict[str, Any] = {
                "q": config.keyword,
                "lat": lat,
                "lon": lon,
                "radius_mi": radius_mi,
                "limit": page_limit,
                "offset": offset,
            }
            payload = self._get_with_retry(_PLACES_URL, params, authorized=True)
            results = payload.get("results", [])
            if not isinstance(results, list):
                raise PlacesAPIError(
                    f"Open Places API returned an unexpected response shape: {payload!r}"
                )

            collected.extend(results)
            offset += len(results)

            logger.info(
                "open_places_search_page_fetched",
                extra={
                    "keyword": config.keyword,
                    "location": config.location,
                    "page_results": len(results),
                    "total_collected": len(collected),
                },
            )

            if not results or len(results) < page_limit:
                break

        return [self._to_business(raw) for raw in collected[: config.max_results]]

    # -- internal helpers -------------------------------------------------

    def _geocode(self, location: str) -> tuple[float, float]:
        """Resolve a free-text location string to a (lat, lon) pair.

        Results are cached per-instance since a single run only geocodes
        one location, and repeated runs with the same location shouldn't
        re-hit Nominatim's free, rate-limited service unnecessarily.

        Args:
            location: Free-text location, e.g. "Austin, Texas".

        Returns:
            A `(latitude, longitude)` tuple.

        Raises:
            PlacesAPIError: If geocoding fails, or no result is found.
        """
        if location in self._geocode_cache:
            return self._geocode_cache[location]

        params = {"q": location, "format": "json", "limit": 1}
        payload = self._get_with_retry(_GEOCODE_URL, params, authorized=False)

        if not isinstance(payload, list) or not payload:
            raise PlacesAPIError(
                f"Could not geocode location {location!r} — no results found. "
                "Try a more specific location (e.g. add a state/country)."
            )

        try:
            lat = float(payload[0]["lat"])
            lon = float(payload[0]["lon"])
        except (KeyError, ValueError, TypeError) as exc:
            raise PlacesAPIError(
                f"Could not parse geocoding response for {location!r}: {exc}"
            ) from exc

        self._geocode_cache[location] = (lat, lon)
        return lat, lon

    def _throttle(self) -> None:
        """Sleep as needed to respect `places_rate_limit_per_sec`."""
        if self._last_request_time is not None:
            min_interval = 1.0 / self._settings.places_rate_limit_per_sec
            elapsed = time.monotonic() - self._last_request_time
            remaining = min_interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_time = time.monotonic()

    def _build_retryer(self) -> Retrying:
        """Build a tenacity `Retrying` instance configured from `Settings`."""
        return Retrying(
            stop=stop_after_attempt(self._settings.retry_attempts),
            wait=wait_exponential(
                multiplier=self._settings.retry_multiplier,
                max=self._settings.retry_max_wait,
            ),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        )

    def _get_with_retry(self, url: str, params: dict[str, Any], *, authorized: bool) -> Any:
        """GET with rate limiting, retry/backoff, and error wrapping.

        Args:
            url: Full request URL.
            params: Query parameters.
            authorized: Whether to send the Open Places API bearer token
                (True for Open Places API calls, False for Nominatim,
                which does not use it and would reject/ignore it).

        Returns:
            The parsed JSON response body.

        Raises:
            PlacesAPIError: On a non-retryable error, exhausted retries, or
                an invalid JSON response.
        """
        headers = {"User-Agent": self._settings.user_agent}
        if authorized:
            headers["Authorization"] = f"Bearer {self._api_key}"

        def _do_request() -> requests.Response:
            self._throttle()
            response = self._session.get(
                url,
                params=params,
                headers=headers,
                timeout=self._settings.request_timeout_seconds,
            )
            response.raise_for_status()
            return response

        return self._execute(_do_request, context={"url": url, "method": "GET"})

    def _execute(
        self,
        do_request: Callable[[], requests.Response],
        context: dict[str, Any],
    ) -> Any:
        """Run `do_request` under the configured retry policy.

        Args:
            do_request: Zero-arg callable performing one HTTP attempt.
            context: Extra fields attached to log messages on failure.

        Returns:
            The parsed JSON response body.

        Raises:
            PlacesAPIError: If the request fails after all retry attempts
                (or on a non-retryable error), or the response body is not
                valid JSON.
        """
        try:
            response = self._build_retryer()(do_request)
        except requests.RequestException as exc:
            logger.error("open_places_api_request_failed", extra=context)
            raise PlacesAPIError(f"Open Places API request failed: {exc}") from exc

        try:
            return response.json()
        except ValueError as exc:
            logger.error("open_places_api_invalid_json", extra=context)
            raise PlacesAPIError(f"Open Places API returned invalid JSON: {exc}") from exc

    @staticmethod
    def _to_business(raw: dict[str, Any]) -> Business:
        """Map a raw Open Places API result into a domain `Business`.

        Parsed defensively (via `.get()`, not strict schema validation):
        Open Places API's published response schema is `place_id, name,
        lat, lon, distance_mi, categories, address fields, confidence`
        plus optional `phone`, `website`, `operating_status`. The exact
        shape of "address fields" is not pinned to one strict layout here,
        so this builds the best available address string from whatever
        the response actually contains rather than raising on a field
        that turns out to be structured differently than expected.

        Args:
            raw: A single raw result dict from the `results` list.

        Returns:
            The corresponding domain `Business` object.
        """
        place_id = str(raw.get("place_id") or raw.get("id") or raw.get("name", "unknown"))
        name = str(raw.get("name") or place_id)

        address = raw.get("address")
        if isinstance(address, str):
            address_str = address
        elif isinstance(address, dict):
            address_str = ", ".join(str(v) for v in address.values() if v not in (None, ""))
        else:
            address_str = ""

        rating_raw = raw.get("rating")
        rating = float(rating_raw) if isinstance(rating_raw, (int, float)) else None

        return Business(
            place_id=place_id,
            name=name,
            address=address_str,
            phone=raw.get("phone"),
            website=raw.get("website"),
            rating=rating,
            review_count=None,  # Open Places API does not expose a review count
        )
