"""Tests for api.open_places_client.OpenPlacesClient.

Every HTTP call (both Nominatim geocoding and Open Places API search) is
mocked via a fake `requests.Session` — no real network access happens in
this test module.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
import requests

from api.open_places_client import OpenPlacesClient
from config.settings import Settings
from domain.exceptions import ConfigError, PlacesAPIError
from domain.models import RunConfig


@pytest.fixture
def fast_settings() -> Settings:
    """Settings tuned for fast, deterministic tests (no real sleeping)."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        open_places_api_key="test-open-places-key",
        anthropic_api_key="test-anthropic-key",
        places_rate_limit_per_sec=1000.0,  # effectively no throttling delay
        retry_attempts=3,
        retry_multiplier=0.001,
        retry_max_wait=0.01,
        request_timeout_seconds=5,
    )


def _mock_response(json_body: Any, status_code: int = 200) -> MagicMock:
    """Build a fake `requests.Response` with a canned JSON body."""
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.json.return_value = json_body
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
    else:
        response.raise_for_status.return_value = None
    return response


_GEOCODE_RESULT = [{"lat": "30.2672", "lon": "-97.7431"}]

_PLACES_RESULT = {
    "results": [
        {
            "place_id": "op_1",
            "name": "Blue Bottle Coffee",
            "address": "123 Main St, Austin, TX",
            "phone": "+15125551234",
            "website": "https://bluebottle.example",
            "rating": 4.5,
        },
        {
            "place_id": "op_2",
            "name": "Corner Cafe",
            "address": {"street": "45 Congress Ave", "city": "Austin"},
            "rating": None,
        },
    ],
    "meta": {"limit": 50, "offset": 0},
}


def test_init_raises_config_error_without_api_key() -> None:
    """Constructing OpenPlacesClient without an API key should fail fast."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        anthropic_api_key="key",
    )

    with pytest.raises(ConfigError):
        OpenPlacesClient(settings=settings)


def test_search_businesses_geocodes_then_searches(fast_settings: Settings) -> None:
    """search_businesses should geocode the location, then query Open Places API."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response(_PLACES_RESULT),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=10)

    businesses = client.search_businesses(config)

    assert len(businesses) == 2
    assert businesses[0].name == "Blue Bottle Coffee"
    assert businesses[0].phone == "+15125551234"
    assert businesses[0].website == "https://bluebottle.example"
    assert businesses[0].rating == 4.5
    assert businesses[1].name == "Corner Cafe"
    assert "Congress Ave" in businesses[1].address
    assert session.get.call_count == 2


def test_search_businesses_caps_at_max_results(fast_settings: Settings) -> None:
    """The returned list should never exceed config.max_results."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response(_PLACES_RESULT),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=1)

    businesses = client.search_businesses(config)

    assert len(businesses) == 1


def test_geocode_result_is_cached_across_calls(fast_settings: Settings) -> None:
    """A second search for the same location should not re-geocode."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response({"results": []}),
        _mock_response({"results": []}),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=5)

    client.search_businesses(config)
    client.search_businesses(config)

    # 1 geocode call + 2 places calls = 3 total, not 4
    assert session.get.call_count == 3


def test_geocode_raises_when_location_not_found(fast_settings: Settings) -> None:
    """An empty geocoding result should raise PlacesAPIError, not crash."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response([])
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(
        keyword="coffee", location="Nowhereville, Nowhere", radius_m=5000, max_results=5
    )

    with pytest.raises(PlacesAPIError):
        client.search_businesses(config)


def test_search_businesses_wraps_http_error(fast_settings: Settings) -> None:
    """A non-retryable HTTP error from Open Places API should raise PlacesAPIError."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response({"error": "bad request"}, status_code=400),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=5)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(config)


def test_search_businesses_wraps_invalid_json(fast_settings: Settings) -> None:
    """A response body that isn't valid JSON should raise PlacesAPIError."""
    session = MagicMock(spec=requests.Session)
    geocode_response = _mock_response(_GEOCODE_RESULT)
    bad_json_response = _mock_response({})
    bad_json_response.json.side_effect = ValueError("not json")
    session.get.side_effect = [geocode_response, bad_json_response]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=5)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(config)


def test_search_businesses_rejects_unexpected_response_shape(fast_settings: Settings) -> None:
    """A `results` field that isn't a list should raise PlacesAPIError, not crash."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response({"results": "not-a-list"}),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=5)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(config)


def test_open_places_request_does_not_send_auth_header_to_nominatim(
    fast_settings: Settings,
) -> None:
    """Nominatim (geocoding) must never receive the Open Places bearer token."""
    session = MagicMock(spec=requests.Session)
    session.get.side_effect = [
        _mock_response(_GEOCODE_RESULT),
        _mock_response({"results": []}),
    ]
    client = OpenPlacesClient(settings=fast_settings, session=session)
    config = RunConfig(keyword="coffee", location="Austin, Texas", radius_m=5000, max_results=5)

    client.search_businesses(config)

    geocode_call = session.get.call_args_list[0]
    places_call = session.get.call_args_list[1]
    assert "Authorization" not in geocode_call.kwargs["headers"]
    assert places_call.kwargs["headers"]["Authorization"] == "Bearer test-open-places-key"
