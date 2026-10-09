# ADR-0004: Google Places API (New) Over Legacy Places API

**Status:** Accepted (Phase 2)
**PRD Reference:** Section 5.1 (Tech Stack, pinned decisions), Section 2 (Requirement #1)

## Decision
Use exclusively `places.googleapis.com/v1` (Text Search (New), Place
Details (New)). The legacy `maps.googleapis.com/maps/api/place/*` API is
never used anywhere in the codebase.

## Reason
The original v1.0 PRD did not pin a specific API version — a
design-review finding, since the legacy and New Places APIs have
different request/response shapes, auth header conventions
(`X-Goog-Api-Key`/`X-Goog-FieldMask` vs. query-string `key=`), and Google
has been steering new integrations toward the New API. Field names and
endpoint shapes used in `api/places_models.py` and `api/places_client.py`
were verified against current Google documentation before writing any
code (not assumed from training data), per the project's "never invent
APIs" rule.

## Alternatives Considered
1. **Legacy Places API.** Rejected — Google positions this as the
   deprecated path for new integrations; building against it now would
   likely require a migration later.
2. **A third-party business-data aggregator (e.g. Yelp Fusion, Foursquare).**
   Rejected — out of scope; PRD explicitly specifies Google Places API as
   the source of truth (Section 2, Section 5.1).

## Pros
- Field mask (`X-Goog-FieldMask`) support means requests only pull the
  fields actually needed, controlling per-request cost.
- Cleaner, more consistent JSON shape (camelCase, nested objects) than the
  legacy API.

## Cons
- Field mask is *mandatory* — an empty/missing field mask is rejected by
  Google outright, so every request path (search and details) must
  remember to set it correctly; a copy-paste error here fails loudly
  rather than silently, which is the safer failure mode but still worth
  flagging as a sharp edge for future contributors.

## Future Impact
Any future addition to the fields requested (e.g. opening hours,
photos) must extend `_SEARCH_FIELD_MASK`/`_DETAILS_FIELD_MASK` in
`api/places_client.py` AND the corresponding `RawPlace` model in
`api/places_models.py` together — they are two halves of one contract and
must be kept in sync.
