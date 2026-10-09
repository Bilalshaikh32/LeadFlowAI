"""Tests for api.places_models.

Fixture payloads mirror the actual Places API (New) response shape from
Google's documentation (camelCase keys, nested displayName object).
"""

from __future__ import annotations

from api.places_models import RawPlace, SearchTextResponse


def test_raw_place_parses_full_google_response_shape() -> None:
    """RawPlace should parse a realistic full Places API (New) place object."""
    payload = {
        "id": "ChIJN1t_tDeuEmsRUsoyG83frY4",
        "displayName": {"text": "Example Cafe", "languageCode": "en"},
        "formattedAddress": "123 Example St, Sydney NSW 2000, Australia",
        "nationalPhoneNumber": "(02) 1234 5678",
        "internationalPhoneNumber": "+61 2 1234 5678",
        "rating": 4.4,
        "userRatingCount": 1287,
        "websiteUri": "https://example.com",
    }

    place = RawPlace.model_validate(payload)

    assert place.id == "ChIJN1t_tDeuEmsRUsoyG83frY4"
    assert place.display_name is not None
    assert place.display_name.text == "Example Cafe"
    assert place.formatted_address == "123 Example St, Sydney NSW 2000, Australia"
    assert place.national_phone_number == "(02) 1234 5678"
    assert place.international_phone_number == "+61 2 1234 5678"
    assert place.rating == 4.4
    assert place.user_rating_count == 1287
    assert place.website_uri == "https://example.com"


def test_raw_place_parses_with_only_required_fields() -> None:
    """RawPlace should parse successfully when optional fields are absent."""
    place = RawPlace.model_validate({"id": "abc123"})

    assert place.id == "abc123"
    assert place.display_name is None
    assert place.formatted_address is None
    assert place.website_uri is None


def test_search_text_response_parses_places_list_and_next_page_token() -> None:
    """SearchTextResponse should parse the `places` list and `nextPageToken`."""
    payload = {
        "places": [
            {"id": "place-1", "displayName": {"text": "Business One"}},
            {"id": "place-2", "displayName": {"text": "Business Two"}},
        ],
        "nextPageToken": "AeCrKXsZWzNVbPzO",
    }

    parsed = SearchTextResponse.model_validate(payload)

    assert len(parsed.places) == 2
    assert parsed.places[0].id == "place-1"
    assert parsed.next_page_token == "AeCrKXsZWzNVbPzO"


def test_search_text_response_defaults_to_empty_list_when_no_places() -> None:
    """SearchTextResponse should default to an empty places list, not error."""
    parsed = SearchTextResponse.model_validate({})

    assert parsed.places == []
    assert parsed.next_page_token is None
