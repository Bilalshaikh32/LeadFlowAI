"""Client for the Google Places API (New).

Only `places.googleapis.com/v1` endpoints are used: Text Search (New) for
business discovery and Place Details (New) for single-place lookups. The
legacy `maps.googleapis.com/maps/api/place/*` API is never used, per PRD
Section 5.1.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests
from pydantic import ValidationError
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from api.base import BasePlacesClient
from api.places_models import RawPlace, SearchTextResponse
from config.logging_config import get_logger
from config.settings import Settings, get_settings
from domain.exceptions import ConfigError, PlacesAPIError
from domain.models import Business, RunConfig

logger = get_logger(__name__)

_BASE_URL = "https://places.googleapis.com/v1"
_SEARCH_TEXT_URL = f"{_BASE_URL}/places:searchText"
_PLACE_DETAILS_URL_TEMPLATE = f"{_BASE_URL}/places/{{place_id}}"
_MAX_PAGE_SIZE = 20  # Places API (New) hard ceiling per request

_SEARCH_FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,"
    "places.nationalPhoneNumber,places.internationalPhoneNumber,"
    "places.rating,places.userRatingCount,places.websiteUri,"
    "nextPageToken"
)
_DETAILS_FIELD_MASK = (
    "id,displayName,formattedAddress,nationalPhoneNumber,"
    "internationalPhoneNumber,rating,userRatingCount,websiteUri"
)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _is_retryable_error(exc: BaseException) -> bool:
    """Decide whether a request exception represents a transient failure.

    Network-level failures (connection errors, timeouts) and specific
    HTTP status codes (429 rate-limited, 5xx server errors) are retried.
    Client errors (400 bad request, 403 invalid key, 404) are NOT retried,
    since retrying them wastes API quota without any chance of success.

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


class PlacesClient(BasePlacesClient):
    """Wraps the Google Places API (New) Text Search and Place Details endpoints.

    Handles authentication headers, rate limiting, retry/backoff (all
    sourced from `Settings`), and mapping raw API responses into domain
    `Business` objects. `requests.Session` is injectable for testing.

    Requires a billed Google Cloud project (`GOOGLE_PLACES_API_KEY`). If
    you don't have Google Cloud billing set up, use `PLACES_PROVIDER=openplaces`
    (the default) instead — see `api/open_places_client.py`.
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
            ConfigError: If `google_places_api_key` is not set.
        """
        self._settings = settings or get_settings()
        if not self._settings.google_places_api_key:
            raise ConfigError(
                "GOOGLE_PLACES_API_KEY is required when PLACES_PROVIDER=google. "
                "Set it in your .env, or switch PLACES_PROVIDER=openplaces to "
                "use the free, no-billing Open Places API instead."
            )
        self._api_key: str = self._settings.google_places_api_key
        self._session = session or requests.Session()
        self._last_request_time: float | None = None

    def search_businesses(self, config: RunConfig) -> list[Business]:
        """Search for businesses matching the given run configuration.

        Pages through Text Search (New) results (up to 20 per page, per
        Google's ceiling) until `config.max_results` businesses have been
        collected or no further pages are available.

        Args:
            config: Search parameters (keyword, location, max_results, etc).

        Returns:
            A list of `Business` domain objects, capped at
            `config.max_results`.

        Raises:
            PlacesAPIError: If the API returns an error, or the response
                cannot be parsed, after retries are exhausted.
        """
        collected: list[RawPlace] = []
        page_token: str | None = None

        while len(collected) < config.max_results:
            remaining = config.max_results - len(collected)
            body: dict[str, Any] = {
                "textQuery": f"{config.keyword} in {config.location}",
                "pageSize": min(_MAX_PAGE_SIZE, remaining),
            }
            if page_token:
                body["pageToken"] = page_token

            payload = self._post_with_retry(_SEARCH_TEXT_URL, body, _SEARCH_FIELD_MASK)
            parsed = self._parse_search_response(payload)

            collected.extend(parsed.places)
            page_token = parsed.next_page_token

            logger.info(
                "places_search_page_fetched",
                extra={
                    "keyword": config.keyword,
                    "location": config.location,
                    "page_results": len(parsed.places),
                    "total_collected": len(collected),
                    "has_next_page": bool(page_token),
                },
            )

            if not page_token or not parsed.places:
                break

        return [self._to_business(raw) for raw in collected[: config.max_results]]

    def get_place_details(self, place_id: str) -> Business:
        """Fetch full details for a single place by its Google Places ID.

        Args:
            place_id: Google Places unique identifier.

        Returns:
            A `Business` domain object built from the details response.

        Raises:
            PlacesAPIError: If the API returns an error, or the response
                cannot be parsed, after retries are exhausted.
        """
        url = _PLACE_DETAILS_URL_TEMPLATE.format(place_id=place_id)
        payload = self._get_with_retry(url, _DETAILS_FIELD_MASK)

        try:
            raw = RawPlace.model_validate(payload)
        except ValidationError as exc:
            logger.error("places_details_parse_error", extra={"place_id": place_id})
            raise PlacesAPIError(
                f"Could not parse place details response for {place_id!r}: {exc}"
            ) from exc

        return self._to_business(raw)

    # -- internal helpers -------------------------------------------------

    def _headers(self, field_mask: str) -> dict[str, str]:
        """Build the standard headers required by Places API (New).

        Args:
            field_mask: Comma-separated list of fields to request (Google
                rejects requests with an empty/missing field mask).

        Returns:
            Header dict including auth, field mask, and the shared
            application User-Agent (PRD Section 5.2 — `USER_AGENT`).
        """
        return {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self._api_key,
            "X-Goog-FieldMask": field_mask,
            "User-Agent": self._settings.user_agent,
        }

    def _throttle(self) -> None:
        """Sleep as needed to respect `places_rate_limit_per_sec` (PRD Section 5.1)."""
        if self._last_request_time is not None:
            min_interval = 1.0 / self._settings.places_rate_limit_per_sec
            elapsed = time.monotonic() - self._last_request_time
            remaining = min_interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_time = time.monotonic()

    def _build_retryer(self) -> Retrying:
        """Build a tenacity `Retrying` instance configured from `Settings`.

        Uses `retry_attempts`, `retry_multiplier`, and `retry_max_wait`
        from `Settings` so every module sharing this pattern in later
        phases reads from one validated source (PRD Section 3).

        Returns:
            A configured `Retrying` instance ready to wrap a request call.
        """
        return Retrying(
            stop=stop_after_attempt(self._settings.retry_attempts),
            wait=wait_exponential(
                multiplier=self._settings.retry_multiplier,
                max=self._settings.retry_max_wait,
            ),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        )

    def _post_with_retry(self, url: str, body: dict[str, Any], field_mask: str) -> dict[str, Any]:
        """POST with rate limiting, retry/backoff, and error wrapping.

        Args:
            url: Full request URL.
            body: JSON request body.
            field_mask: Field mask for the `X-Goog-FieldMask` header.

        Returns:
            The parsed JSON response body.

        Raises:
            PlacesAPIError: On a non-retryable error, exhausted retries, or
                an invalid JSON response.
        """

        def _do_request() -> requests.Response:
            self._throttle()
            response = self._session.post(
                url,
                json=body,
                headers=self._headers(field_mask),
                timeout=self._settings.request_timeout_seconds,
            )
            response.raise_for_status()
            return response

        return self._execute(_do_request, context={"url": url, "method": "POST"})

    def _get_with_retry(self, url: str, field_mask: str) -> dict[str, Any]:
        """GET with rate limiting, retry/backoff, and error wrapping.

        Args:
            url: Full request URL.
            field_mask: Field mask for the `X-Goog-FieldMask` header.

        Returns:
            The parsed JSON response body.

        Raises:
            PlacesAPIError: On a non-retryable error, exhausted retries, or
                an invalid JSON response.
        """

        def _do_request() -> requests.Response:
            self._throttle()
            response = self._session.get(
                url,
                headers=self._headers(field_mask),
                timeout=self._settings.request_timeout_seconds,
            )
            response.raise_for_status()
            return response

        return self._execute(_do_request, context={"url": url, "method": "GET"})

    def _execute(
        self,
        do_request: Callable[[], requests.Response],
        context: dict[str, Any],
    ) -> dict[str, Any]:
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
            logger.error("places_api_request_failed", extra=context)
            raise PlacesAPIError(f"Google Places API request failed: {exc}") from exc

        try:
            return response.json()  # type: ignore[no-any-return]
        except ValueError as exc:
            logger.error("places_api_invalid_json", extra=context)
            raise PlacesAPIError(f"Google Places API returned invalid JSON: {exc}") from exc

    def _parse_search_response(self, payload: dict[str, Any]) -> SearchTextResponse:
        """Validate and parse a raw `searchText` response body.

        Args:
            payload: Parsed JSON response body.

        Returns:
            A validated `SearchTextResponse`.

        Raises:
            PlacesAPIError: If the payload does not match the expected shape.
        """
        try:
            return SearchTextResponse.model_validate(payload)
        except ValidationError as exc:
            logger.error("places_search_parse_error")
            raise PlacesAPIError(f"Could not parse Places API search response: {exc}") from exc

    @staticmethod
    def _to_business(raw: RawPlace) -> Business:
        """Map a raw Places API (New) result into a domain `Business`.

        Args:
            raw: A validated raw place result.

        Returns:
            The corresponding domain `Business` object. Falls back to the
            place ID as the name if `displayName` was not returned (should
            not happen given the requested field mask, but kept defensive).
        """
        return Business(
            place_id=raw.id,
            name=raw.display_name.text if raw.display_name else raw.id,
            address=raw.formatted_address or "",
            phone=raw.national_phone_number or raw.international_phone_number,
            website=raw.website_uri,
            rating=raw.rating,
            review_count=raw.user_rating_count,
        )
