"""Tests for api.places_client.PlacesClient.

Every HTTP call is mocked via a fake `requests.Session` — no real network
access happens in this test module (PRD requirement: mock every HTTP
request).
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
from pytest_mock import MockerFixture

from api.places_client import PlacesClient
from config.settings import Settings
from domain.exceptions import PlacesAPIError
from domain.models import RunConfig


@pytest.fixture
def fast_settings() -> Settings:
    """Settings tuned for fast, deterministic tests (no real sleeping)."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        google_places_api_key="test-places-key",
        anthropic_api_key="test-anthropic-key",
        places_rate_limit_per_sec=1000.0,  # effectively no throttling delay
        retry_attempts=3,
        retry_multiplier=0.001,
        retry_max_wait=0.01,
        request_timeout_seconds=5,
    )


def _mock_response(status_code: int, json_body: dict[str, Any]) -> MagicMock:
    """Build a fake `requests.Response` with the given status and JSON body."""
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.json.return_value = json_body

    if status_code >= 400:
        http_error = requests.HTTPError(f"{status_code} error")
        http_error.response = response
        response.raise_for_status.side_effect = http_error
    else:
        response.raise_for_status.return_value = None

    return response


def _run_config(max_results: int = 5) -> RunConfig:
    return RunConfig(
        keyword="dentist",
        location="Karachi, Pakistan",
        radius_m=5000,
        max_results=max_results,
    )


# -- search_businesses --------------------------------------------------


def test_search_businesses_maps_single_page_results(fast_settings: Settings) -> None:
    """A single-page search response should map cleanly to Business objects."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(
        200,
        {
            "places": [
                {
                    "id": "place-1",
                    "displayName": {"text": "Bright Smile Dental"},
                    "formattedAddress": "1 Main St, Karachi",
                    "nationalPhoneNumber": "021-1234567",
                    "rating": 4.5,
                    "userRatingCount": 120,
                    "websiteUri": "https://brightsmile.example",
                }
            ]
        },
    )
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=5))

    assert len(results) == 1
    assert results[0].place_id == "place-1"
    assert results[0].name == "Bright Smile Dental"
    assert results[0].website == "https://brightsmile.example"
    assert results[0].rating == 4.5
    session.post.assert_called_once()


def test_search_businesses_uses_correct_url_and_headers(fast_settings: Settings) -> None:
    """The request must hit places:searchText with the required headers."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(200, {"places": []})
    client = PlacesClient(settings=fast_settings, session=session)

    client.search_businesses(_run_config(max_results=5))

    call = session.post.call_args
    assert call.args[0] == "https://places.googleapis.com/v1/places:searchText"
    headers = call.kwargs["headers"]
    assert headers["X-Goog-Api-Key"] == "test-places-key"
    assert headers["User-Agent"] == fast_settings.user_agent
    assert "places.displayName" in headers["X-Goog-FieldMask"]
    assert "nextPageToken" in headers["X-Goog-FieldMask"]


def test_search_businesses_never_uses_legacy_endpoint(fast_settings: Settings) -> None:
    """The client must never call the legacy maps.googleapis.com endpoint."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(200, {"places": []})
    client = PlacesClient(settings=fast_settings, session=session)

    client.search_businesses(_run_config(max_results=5))

    call = session.post.call_args
    assert "maps.googleapis.com" not in call.args[0]
    assert call.args[0].startswith("https://places.googleapis.com/v1/")


def test_search_businesses_paginates_until_max_results(fast_settings: Settings) -> None:
    """Search should follow nextPageToken until max_results is reached."""
    session = MagicMock(spec=requests.Session)
    page_one = _mock_response(
        200,
        {
            "places": [
                {"id": f"place-{i}", "displayName": {"text": f"Biz {i}"}} for i in range(20)
            ],
            "nextPageToken": "token-2",
        },
    )
    page_two = _mock_response(
        200,
        {"places": [{"id": "place-20", "displayName": {"text": "Biz 20"}}]},
    )
    session.post.side_effect = [page_one, page_two]
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=21))

    assert len(results) == 21
    assert session.post.call_count == 2
    second_call_body = session.post.call_args_list[1].kwargs["json"]
    assert second_call_body["pageToken"] == "token-2"


def test_search_businesses_stops_when_no_next_page_token(fast_settings: Settings) -> None:
    """Search should stop paginating once nextPageToken is absent, even if under max_results."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(
        200, {"places": [{"id": "place-1", "displayName": {"text": "Only Biz"}}]}
    )
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=50))

    assert len(results) == 1
    session.post.assert_called_once()


def test_search_businesses_retries_on_transient_error_then_succeeds(
    fast_settings: Settings,
) -> None:
    """A 503 followed by a 200 should succeed after one retry."""
    session = MagicMock(spec=requests.Session)
    session.post.side_effect = [
        _mock_response(503, {}),
        _mock_response(200, {"places": [{"id": "place-1", "displayName": {"text": "Biz"}}]}),
    ]
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=5))

    assert len(results) == 1
    assert session.post.call_count == 2


def test_search_businesses_retries_on_timeout_then_succeeds(fast_settings: Settings) -> None:
    """A requests.Timeout on the first attempt should be retried and then succeed."""
    session = MagicMock(spec=requests.Session)
    session.post.side_effect = [
        requests.Timeout("request timed out"),
        _mock_response(200, {"places": [{"id": "place-1", "displayName": {"text": "Biz"}}]}),
    ]
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=5))

    assert len(results) == 1
    assert session.post.call_count == 2


def test_search_businesses_retries_on_connection_error_then_succeeds(
    fast_settings: Settings,
) -> None:
    """A requests.ConnectionError on the first attempt should be retried and then succeed."""
    session = MagicMock(spec=requests.Session)
    session.post.side_effect = [
        requests.ConnectionError("connection refused"),
        _mock_response(200, {"places": [{"id": "place-1", "displayName": {"text": "Biz"}}]}),
    ]
    client = PlacesClient(settings=fast_settings, session=session)

    results = client.search_businesses(_run_config(max_results=5))

    assert len(results) == 1
    assert session.post.call_count == 2


def test_search_businesses_raises_places_api_error_when_retries_exhausted(
    fast_settings: Settings,
) -> None:
    """Persistent 500 errors should raise PlacesAPIError after retry_attempts tries."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(500, {})
    client = PlacesClient(settings=fast_settings, session=session)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(_run_config(max_results=5))

    assert session.post.call_count == fast_settings.retry_attempts


def test_search_businesses_does_not_retry_client_error(fast_settings: Settings) -> None:
    """A 400 bad request should raise immediately without retrying (wastes quota otherwise)."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(400, {"error": {"message": "bad request"}})
    client = PlacesClient(settings=fast_settings, session=session)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(_run_config(max_results=5))

    session.post.assert_called_once()


def test_search_businesses_raises_on_invalid_json_response(fast_settings: Settings) -> None:
    """A response that isn't valid JSON should raise PlacesAPIError."""
    session = MagicMock(spec=requests.Session)
    response = MagicMock(spec=requests.Response)
    response.status_code = 200
    response.raise_for_status.return_value = None
    response.json.side_effect = ValueError("not json")
    session.post.return_value = response
    client = PlacesClient(settings=fast_settings, session=session)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(_run_config(max_results=5))


def test_search_businesses_raises_on_unparseable_response_shape(fast_settings: Settings) -> None:
    """A 200 response with a shape that fails validation should raise PlacesAPIError."""
    session = MagicMock(spec=requests.Session)
    session.post.return_value = _mock_response(200, {"places": "not-a-list"})
    client = PlacesClient(settings=fast_settings, session=session)

    with pytest.raises(PlacesAPIError):
        client.search_businesses(_run_config(max_results=5))


# -- get_place_details ----------------------------------------------------


def test_get_place_details_maps_response_to_business(fast_settings: Settings) -> None:
    """get_place_details should return a Business built from the details response."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response(
        200,
        {
            "id": "place-1",
            "displayName": {"text": "Bright Smile Dental"},
            "formattedAddress": "1 Main St, Karachi",
            "websiteUri": "https://brightsmile.example",
            "rating": 4.5,
            "userRatingCount": 120,
        },
    )
    client = PlacesClient(settings=fast_settings, session=session)

    business = client.get_place_details("place-1")

    assert business.place_id == "place-1"
    assert business.name == "Bright Smile Dental"
    assert business.website == "https://brightsmile.example"
    call = session.get.call_args
    assert call.args[0] == "https://places.googleapis.com/v1/places/place-1"
    assert "maps.googleapis.com" not in call.args[0]


def test_get_place_details_includes_user_agent_header(fast_settings: Settings) -> None:
    """Every request, including Place Details, must carry the shared User-Agent."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response(200, {"id": "place-1"})
    client = PlacesClient(settings=fast_settings, session=session)

    client.get_place_details("place-1")

    headers = session.get.call_args.kwargs["headers"]
    assert headers["User-Agent"] == fast_settings.user_agent


def test_get_place_details_raises_places_api_error_on_failure(fast_settings: Settings) -> None:
    """A persistent failure fetching place details should raise PlacesAPIError."""
    session = MagicMock(spec=requests.Session)
    session.get.return_value = _mock_response(404, {"error": {"message": "not found"}})
    client = PlacesClient(settings=fast_settings, session=session)

    with pytest.raises(PlacesAPIError):
        client.get_place_details("unknown-place")

    session.get.assert_called_once()  # 404 is a client error, not retried


# -- _throttle --------------------------------------------------------------


def test_throttle_does_not_sleep_on_first_call(mocker: MockerFixture) -> None:
    """The very first call to _throttle should never sleep (no prior request yet)."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        google_places_api_key="key",
        anthropic_api_key="key",
        places_rate_limit_per_sec=2.0,  # min_interval = 0.5s
    )
    client = PlacesClient(settings=settings, session=MagicMock(spec=requests.Session))
    mock_sleep = mocker.patch("api.places_client.time.sleep")
    mocker.patch("api.places_client.time.monotonic", return_value=100.0)

    client._throttle()

    mock_sleep.assert_not_called()


def test_throttle_sleeps_for_expected_delay_when_called_too_soon(
    mocker: MockerFixture,
) -> None:
    """_throttle should sleep exactly (min_interval - elapsed) when called too soon.

    places_rate_limit_per_sec=2.0 -> min_interval=0.5s. The second call happens
    only 0.1s (simulated) after the first, so it must sleep 0.4s.
    """
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        google_places_api_key="key",
        anthropic_api_key="key",
        places_rate_limit_per_sec=2.0,  # min_interval = 0.5s
    )
    client = PlacesClient(settings=settings, session=MagicMock(spec=requests.Session))
    mock_sleep = mocker.patch("api.places_client.time.sleep")
    mock_monotonic = mocker.patch("api.places_client.time.monotonic")
    # Call 1 (sets _last_request_time): t=0.0
    # Call 2 (elapsed check): t=0.1  -> elapsed=0.1, remaining=0.5-0.1=0.4 -> sleep(0.4)
    # Call 2 (sets new _last_request_time): t=0.1
    mock_monotonic.side_effect = [0.0, 0.1, 0.1]

    client._throttle()  # first call: no sleep
    client._throttle()  # second call: too soon, must sleep

    mock_sleep.assert_called_once()
    slept_for = mock_sleep.call_args.args[0]
    assert slept_for == pytest.approx(0.4, abs=1e-9)


def test_throttle_does_not_sleep_when_enough_time_has_elapsed(
    mocker: MockerFixture,
) -> None:
    """_throttle should not sleep if the min_interval has already elapsed."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        google_places_api_key="key",
        anthropic_api_key="key",
        places_rate_limit_per_sec=2.0,  # min_interval = 0.5s
    )
    client = PlacesClient(settings=settings, session=MagicMock(spec=requests.Session))
    mock_sleep = mocker.patch("api.places_client.time.sleep")
    mock_monotonic = mocker.patch("api.places_client.time.monotonic")
    # Call 1: t=0.0. Call 2: t=1.0 -> elapsed=1.0s > min_interval=0.5s, no sleep.
    mock_monotonic.side_effect = [0.0, 1.0, 1.0]

    client._throttle()
    client._throttle()

    mock_sleep.assert_not_called()
