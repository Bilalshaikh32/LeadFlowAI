"""Shared retry/backoff helper built from Settings (ADR-0006).

Every module making outbound network calls builds its retry policy from
the same three `Settings` fields via this helper, so retry behavior across
`api/`, `scraper/`, and `screenshot/` stays centrally tunable. Introduced
when the identical `_build_retryer()` pattern reached its third
independent occurrence (Phase 4 — `screenshot/capture.py`), per
ADR-0006's stated extraction trigger.

NOTE: `api/places_client.py` (Phase 2) and `scraper/fetcher.py` (Phase 3)
still contain their own local copies of this pattern, written before this
helper existed. Per this project's phase-discipline rules, already-frozen
phase files are not silently refactored — migrating them to use this
helper is flagged as an Optional Improvement pending explicit approval in
the Phase 4 completion report, not applied automatically here.
"""

from __future__ import annotations

from collections.abc import Callable

from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from config.settings import Settings


def build_retryer(settings: Settings, is_retryable: Callable[[BaseException], bool]) -> Retrying:
    """Build a tenacity `Retrying` instance configured from `Settings`.

    Args:
        settings: Validated application settings providing
            `retry_attempts`, `retry_multiplier`, and `retry_max_wait`.
        is_retryable: Predicate deciding whether a given exception should
            be retried. Callers should only mark genuinely transient
            failures as retryable — never security decisions (e.g.
            `SSRFBlockedError`) or non-retryable client errors (e.g. HTTP
            400/403).

    Returns:
        A configured `Retrying` instance ready to wrap a zero-arg callable.
    """
    return Retrying(
        stop=stop_after_attempt(settings.retry_attempts),
        wait=wait_exponential(multiplier=settings.retry_multiplier, max=settings.retry_max_wait),
        retry=retry_if_exception(is_retryable),
        reraise=True,
    )
