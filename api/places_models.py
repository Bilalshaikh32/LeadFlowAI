"""Raw Google Places API (New) response models.

These mirror the third-party JSON shape returned by
`places.googleapis.com/v1` (including Google's camelCase field names,
exposed here as snake_case attributes via `alias=`). They are intentionally
kept separate from `domain.models.Business` so a Google API shape change
never leaks into the rest of the application (PRD Section 4).

Field names and endpoint shapes verified against the current Places API
(New) documentation (Text Search (New), Place Details (New)) — only
officially documented fields are modeled here.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RawDisplayName(BaseModel):
    """The `displayName` object embedded in a Places API (New) place result.

    Attributes:
        text: Human-readable display name of the place.
        language_code: BCP-47 language code of `text`, if provided.
    """

    model_config = ConfigDict(populate_by_name=True)

    text: str
    language_code: str | None = Field(default=None, alias="languageCode")


class RawPlace(BaseModel):
    """A single place object as returned by Places API (New).

    Field names follow Google's camelCase JSON via `alias=`, while the
    Python-facing attribute names stay snake_case per PEP 8. Only the
    fields LeadFlow AI actually requests (see `_SEARCH_FIELD_MASK` /
    `_DETAILS_FIELD_MASK` in `places_client.py`) are modeled.

    Attributes:
        id: Google Places unique identifier.
        display_name: The place's display name object.
        formatted_address: Full formatted street address.
        national_phone_number: Phone number in national format.
        international_phone_number: Phone number in international format.
        rating: Average user rating (0.0-5.0).
        user_rating_count: Total number of user ratings.
        website_uri: The place's authoritative website URL.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str
    display_name: RawDisplayName | None = Field(default=None, alias="displayName")
    formatted_address: str | None = Field(default=None, alias="formattedAddress")
    national_phone_number: str | None = Field(default=None, alias="nationalPhoneNumber")
    international_phone_number: str | None = Field(default=None, alias="internationalPhoneNumber")
    rating: float | None = None
    user_rating_count: int | None = Field(default=None, alias="userRatingCount")
    website_uri: str | None = Field(default=None, alias="websiteUri")


class SearchTextResponse(BaseModel):
    """Top-level response body of a Text Search (New) `places:searchText` request.

    Attributes:
        places: The list of matching places on this page of results.
        next_page_token: Token to pass as `pageToken` in a follow-up
            request to fetch the next page, if more results are available.
    """

    model_config = ConfigDict(populate_by_name=True)

    places: list[RawPlace] = Field(default_factory=list)
    next_page_token: str | None = Field(default=None, alias="nextPageToken")
