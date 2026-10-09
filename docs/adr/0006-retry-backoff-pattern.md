# ADR-0006: Shared Retry/Backoff Pattern via Tenacity

**Status:** Accepted; **partially superseded by extraction in Phase 4** (see Future Impact)
**PRD Reference:** Section 3 (Retry mechanisms), Section 5.1 (`tenacity`), Section 5.2 (`RETRY_ATTEMPTS`/`RETRY_MULTIPLIER`/`RETRY_MAX_WAIT`)

## Decision
Every module making outbound network calls (`api/places_client.py`,
`scraper/fetcher.py`, and later `ai/outreach_generator.py`) builds a
`tenacity.Retrying` instance from the same three `Settings` fields
(`retry_attempts`, `retry_multiplier`, `retry_max_wait`), and each defines
its own local `_is_retryable_error(exc) -> bool` predicate so that only
transient failures (connection errors, timeouts, 429/5xx) are retried —
never 4xx client errors, and never security-decision exceptions
(`SSRFBlockedError`).

## Reason
Retry settings were originally hardcoded ad hoc per module in earlier
drafts of the PRD. A design-review follow-up explicitly requested shared,
validated `Settings` fields so every module reads from one source instead
of drifting independently.

## Alternatives Considered
1. **A shared retry-decorator/helper module (e.g. `common/retry.py`).**
   Considered and explicitly deferred — see Phase 2 and Phase 3 completion
   reviews. Two modules independently implementing the identical
   `_build_retryer()` pattern is minor, acceptable duplication for now;
   extracting a shared helper before a third consumer (`ai/`) exists would
   be speculative. This will be revisited when Phase 6 is built — if the
   pattern repeats a third time, it should be extracted then, not before.
2. **Retry at the `app.py` orchestration layer instead of per-module.**
   Rejected — retry needs to happen *inside* a single logical operation
   (one HTTP call), not around a whole lead's processing pipeline, or a
   retry would redundantly redo already-succeeded steps.

## Pros
- One validated source of truth for retry tuning (`Settings`), adjustable
  via `.env` without code changes.
- Explicit `_is_retryable_error` predicates prevent wasting API quota
  retrying requests that can never succeed (403 invalid key, 400 bad
  request).

## Cons
- Duplicated `_build_retryer()` implementation in two files today
  (`api/places_client.py`, `scraper/fetcher.py`) — tracked as technical
  debt in both phases' completion reviews, not hidden.

## Future Impact
**Update (Phase 4):** The predicted third occurrence happened —
`screenshot/capture.py` needed the identical pattern. Per this ADR's own
stated trigger, the pattern was extracted into `config/retry.py::build_retryer()`
and `screenshot/capture.py` uses it. `api/places_client.py` (Phase 2) and
`scraper/fetcher.py` (Phase 3) still contain their own local copies —
these are **frozen phase files** and were deliberately NOT refactored to
use the new shared helper, per the phase-discipline rule against silently
modifying completed phases. Migrating them is flagged as an **Optional
Improvement pending explicit approval** in the Phase 4 completion report,
not applied automatically.

**Update (Phase 6):** `ai/outreach_generator.py` became the 4th consumer
of `config/retry.py::build_retryer()`, further validating the extraction
decision. `api/places_client.py` and `scraper/fetcher.py` remain
unmigrated (still frozen). If a fifth consumer appears, the case for
migrating the two remaining holdouts (with explicit user approval) gets
stronger — three of four current network-calling modules now share one
implementation; the two oldest are the outliers, not the norm.
