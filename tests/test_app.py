"""Tests for app.py's Phase 8A functions: validation and cost estimation.

These are the only pieces of app.py testable without a Streamlit runtime
-- deliberately kept as plain functions for exactly this reason. UI
rendering functions (render_sidebar, etc.) are thin wrappers around
Streamlit widgets and are not unit tested here; they'll be covered by
Phase 8C's "final integration testing" pass instead.

Phase 8B adds tests for the orchestration functions (process_website,
process_leads_batch, generate_outreach_drafts, search_businesses) --
these ARE directly testable since they take their dependencies as
constructor-injected instances or are mocked at the module level, and
never call Streamlit widgets themselves (only the render_* functions do).
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from api.open_places_client import OpenPlacesClient
from api.places_client import PlacesClient
from app import (
    _build_places_client,
    estimate_run_cost,
    format_cost_breakdown,
    generate_outreach_drafts,
    process_leads_batch,
    process_website,
    search_businesses,
    validate_and_build_run_config,
)
from config.settings import Settings
from domain.exceptions import FetchError, PlacesAPIError, ScreenshotError
from domain.models import AuditResult, Business, Lead, OutreachDraft, RunConfig
from export.excel_exporter import ExcelExporter
from scraper.fetcher import FetchResult


def test_validate_and_build_run_config_returns_valid_config() -> None:
    """Valid inputs should produce a matching RunConfig."""
    config = validate_and_build_run_config(
        keyword="dentist",
        location="Karachi, Pakistan",
        radius_m=5000,
        max_results=10,
        run_audit=True,
        generate_outreach=True,
        max_leads_per_run=100,
    )

    assert config.keyword == "dentist"
    assert config.location == "Karachi, Pakistan"
    assert config.radius_m == 5000
    assert config.max_results == 10
    assert config.run_audit is True
    assert config.generate_outreach is True


def test_validate_and_build_run_config_strips_whitespace() -> None:
    """Leading/trailing whitespace in keyword/location should be stripped."""
    config = validate_and_build_run_config(
        keyword="  dentist  ",
        location="  Karachi  ",
        radius_m=5000,
        max_results=10,
        run_audit=True,
        generate_outreach=True,
        max_leads_per_run=100,
    )

    assert config.keyword == "dentist"
    assert config.location == "Karachi"


def test_validate_and_build_run_config_rejects_empty_keyword() -> None:
    """An empty keyword should raise ValueError with a clear message."""
    with pytest.raises(ValueError, match="Keyword is required"):
        validate_and_build_run_config(
            keyword="",
            location="Karachi",
            radius_m=5000,
            max_results=10,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


def test_validate_and_build_run_config_rejects_whitespace_only_keyword() -> None:
    """A whitespace-only keyword should be treated as empty."""
    with pytest.raises(ValueError, match="Keyword is required"):
        validate_and_build_run_config(
            keyword="   ",
            location="Karachi",
            radius_m=5000,
            max_results=10,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


def test_validate_and_build_run_config_rejects_empty_location() -> None:
    """An empty location should raise ValueError with a clear message."""
    with pytest.raises(ValueError, match="Location is required"):
        validate_and_build_run_config(
            keyword="dentist",
            location="",
            radius_m=5000,
            max_results=10,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


@pytest.mark.parametrize("radius_m", [0, 99, 50001, 100000])
def test_validate_and_build_run_config_rejects_out_of_range_radius(radius_m: int) -> None:
    """Radius outside [100, 50000] should raise ValueError."""
    with pytest.raises(ValueError, match="Radius must be between"):
        validate_and_build_run_config(
            keyword="dentist",
            location="Karachi",
            radius_m=radius_m,
            max_results=10,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


@pytest.mark.parametrize("radius_m", [100, 5000, 50000])
def test_validate_and_build_run_config_accepts_boundary_radius(radius_m: int) -> None:
    """Radius at the exact boundaries (100 and 50000) should be accepted."""
    config = validate_and_build_run_config(
        keyword="dentist",
        location="Karachi",
        radius_m=radius_m,
        max_results=10,
        run_audit=True,
        generate_outreach=True,
        max_leads_per_run=100,
    )

    assert config.radius_m == radius_m


def test_validate_and_build_run_config_rejects_zero_max_results() -> None:
    """max_results of 0 should raise ValueError."""
    with pytest.raises(ValueError, match="Max results must be between"):
        validate_and_build_run_config(
            keyword="dentist",
            location="Karachi",
            radius_m=5000,
            max_results=0,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


def test_validate_and_build_run_config_rejects_max_results_over_cap() -> None:
    """max_results above max_leads_per_run must be rejected -- enforced in
    code, not just the UI widget's bounds (PRD Section 7.1)."""
    with pytest.raises(ValueError, match="Max results must be between"):
        validate_and_build_run_config(
            keyword="dentist",
            location="Karachi",
            radius_m=5000,
            max_results=101,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=100,
        )


def test_validate_and_build_run_config_accepts_max_results_at_cap() -> None:
    """max_results exactly at max_leads_per_run should be accepted."""
    config = validate_and_build_run_config(
        keyword="dentist",
        location="Karachi",
        radius_m=5000,
        max_results=100,
        run_audit=True,
        generate_outreach=True,
        max_leads_per_run=100,
    )

    assert config.max_results == 100


def test_validate_and_build_run_config_respects_custom_max_leads_per_run() -> None:
    """The cap should follow whatever max_leads_per_run is passed, not a hardcoded value."""
    with pytest.raises(ValueError, match="Max results must be between 1 and 5"):
        validate_and_build_run_config(
            keyword="dentist",
            location="Karachi",
            radius_m=5000,
            max_results=10,
            run_audit=True,
            generate_outreach=True,
            max_leads_per_run=5,
        )


# -- estimate_run_cost ----------------------------------------------------


def test_estimate_run_cost_without_outreach() -> None:
    """Cost estimate without AI outreach should only include Places API cost."""
    cost = estimate_run_cost(max_results=10, generate_outreach=False)

    assert cost == pytest.approx(0.17, abs=0.001)


def test_estimate_run_cost_with_outreach() -> None:
    """Cost estimate with AI outreach should include both Places and AI cost."""
    cost = estimate_run_cost(max_results=10, generate_outreach=True)

    assert cost == pytest.approx(0.27, abs=0.001)


def test_estimate_run_cost_scales_with_max_results() -> None:
    """Cost estimate should scale linearly with max_results."""
    cost_10 = estimate_run_cost(max_results=10, generate_outreach=False)
    cost_20 = estimate_run_cost(max_results=20, generate_outreach=False)

    assert cost_20 == pytest.approx(cost_10 * 2, abs=0.001)


def test_estimate_run_cost_zero_results_is_zero() -> None:
    """Zero max_results should produce zero estimated cost."""
    assert estimate_run_cost(max_results=0, generate_outreach=True) == 0.0


# -- Phase 8B: orchestration functions ------------------------------------


@pytest.fixture
def fast_settings() -> Settings:
    """Settings tuned for fast, deterministic tests (no real sleeping)."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        places_provider="google",  # existing tests below mock app.PlacesClient
        google_places_api_key="key",
        anthropic_api_key="key",
        retry_attempts=2,
        retry_multiplier=0.001,
        retry_max_wait=0.01,
        request_timeout_seconds=5,
        max_concurrent_requests=3,
    )


def _business(website: str | None = "https://biz.example") -> Business:
    return Business(place_id="p1", name="Test Biz", address="1 Main St", website=website)


def _audit_result() -> AuditResult:
    return AuditResult(
        url="https://biz.example",
        has_https=True,
        has_title=True,
        has_meta_desc=True,
        has_contact_page=True,
        has_social_links=False,
        has_cta=True,
        mobile_friendly=True,
        score=85,
    )


# -- search_businesses ------------------------------------------------------


def test_search_businesses_delegates_to_places_client(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """search_businesses should construct a PlacesClient and call search_businesses."""
    mock_client_cls = mocker.patch("app.PlacesClient")
    mock_client_cls.return_value.search_businesses.return_value = [_business()]
    config = RunConfig(keyword="dentist", location="Karachi", radius_m=5000, max_results=5)

    result = search_businesses(config, fast_settings)

    assert result == [_business()]
    mock_client_cls.assert_called_once_with(settings=fast_settings)


def test_search_businesses_propagates_places_api_error(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """A PlacesAPIError from the client should propagate, not be swallowed."""
    mock_client_cls = mocker.patch("app.PlacesClient")
    mock_client_cls.return_value.search_businesses.side_effect = PlacesAPIError("boom")
    config = RunConfig(keyword="dentist", location="Karachi", radius_m=5000, max_results=5)

    with pytest.raises(PlacesAPIError):
        search_businesses(config, fast_settings)


def test_search_businesses_defaults_to_open_places_client(mocker: MockerFixture) -> None:
    """With no PLACES_PROVIDER set, search_businesses should use OpenPlacesClient."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        open_places_api_key="key",
        anthropic_api_key="key",
    )
    mock_client_cls = mocker.patch("app.OpenPlacesClient")
    mock_client_cls.return_value.search_businesses.return_value = [_business()]
    config = RunConfig(keyword="cafe", location="Austin, Texas", radius_m=5000, max_results=5)

    result = search_businesses(config, settings)

    assert result == [_business()]
    mock_client_cls.assert_called_once_with(settings=settings)


def test_build_places_client_selects_google_provider(fast_settings: Settings) -> None:
    """places_provider='google' should build a PlacesClient instance."""
    client = _build_places_client(fast_settings)

    assert isinstance(client, PlacesClient)


def test_build_places_client_selects_openplaces_provider() -> None:
    """places_provider='openplaces' (default) should build an OpenPlacesClient."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        open_places_api_key="key",
        anthropic_api_key="key",
    )

    client = _build_places_client(settings)

    assert isinstance(client, OpenPlacesClient)


# -- process_website ----------------------------------------------------


def test_process_website_skips_lead_with_no_website() -> None:
    """A lead with no website should be returned unchanged, no calls made."""
    lead = Lead(business=_business(website=None))
    mock_fetcher = MagicMock()
    mock_auditor = MagicMock()
    mock_screenshot_engine = MagicMock()

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True)

    assert result is lead
    mock_fetcher.fetch.assert_not_called()
    mock_screenshot_engine.capture.assert_not_called()


def test_process_website_happy_path_populates_everything() -> None:
    """A successful fetch+audit+screenshot should populate contacts, audit, and screenshot."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.return_value = FetchResult(
        requested_url="https://biz.example",
        final_url="https://biz.example",
        status_code=200,
        html="<html><body>Contact: hi@biz.example</body></html>",
        content_type="text/html",
    )
    mock_auditor = MagicMock()
    mock_auditor.audit.return_value = _audit_result()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.return_value = Path("/tmp/shot.png")

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True)

    assert result.contacts == ["hi@biz.example"]
    assert result.audit is not None
    assert result.audit.score == 85
    assert result.screenshot_path == Path("/tmp/shot.png")


def test_process_website_skips_audit_when_run_audit_false() -> None:
    """When run_audit=False, fetch/contacts/audit should be skipped, screenshot still attempted."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_auditor = MagicMock()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.return_value = Path("/tmp/shot.png")

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, False)

    mock_fetcher.fetch.assert_not_called()
    assert result.audit is None
    mock_screenshot_engine.capture.assert_called_once()


def test_process_website_fetch_failure_still_attempts_screenshot() -> None:
    """A fetch failure should be swallowed, and screenshot should still be attempted."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.side_effect = FetchError("network error")
    mock_auditor = MagicMock()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.return_value = Path("/tmp/shot.png")

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True)

    assert result.audit is None
    assert result.contacts == []
    mock_screenshot_engine.capture.assert_called_once()


def test_process_website_screenshot_failure_does_not_lose_audit() -> None:
    """A screenshot failure should be swallowed without discarding earlier audit results."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.return_value = FetchResult(
        requested_url="https://biz.example",
        final_url="https://biz.example",
        status_code=200,
        html="<html></html>",
        content_type="text/html",
    )
    mock_auditor = MagicMock()
    mock_auditor.audit.return_value = _audit_result()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.side_effect = Exception("playwright crashed")

    # ScreenshotError specifically, not a generic Exception, is what's caught --
    # verify with the real exception type instead.
    from domain.exceptions import ScreenshotError

    mock_screenshot_engine.capture.side_effect = ScreenshotError("capture failed")

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True)

    assert result.audit is not None
    assert result.audit.score == 85
    assert result.screenshot_path is None


# -- process_leads_batch ----------------------------------------------------


def test_process_leads_batch_processes_all_leads(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """process_leads_batch should run process_website for every lead via the thread pool."""
    mocker.patch("app.SafeFetcher")
    mocker.patch("app.WebsiteAuditor")
    mock_screenshot_cls = mocker.patch("app.PlaywrightScreenshotEngine")
    mock_screenshot_cls.return_value.capture.return_value = None

    leads = [Lead(business=_business(website=None)) for _ in range(5)]

    result = process_leads_batch(leads, fast_settings, run_audit=True)

    assert len(result) == 5


def test_process_leads_batch_respects_max_concurrent_requests(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """The ThreadPoolExecutor should be sized from settings.max_concurrent_requests (ADR-0002)."""
    mocker.patch("app.SafeFetcher")
    mocker.patch("app.WebsiteAuditor")
    mocker.patch("app.PlaywrightScreenshotEngine")
    mock_executor_cls = mocker.patch("app.ThreadPoolExecutor")
    mock_executor_cls.return_value.__enter__.return_value.map.return_value = iter([])

    process_leads_batch([], fast_settings, run_audit=True)

    mock_executor_cls.assert_called_once_with(max_workers=fast_settings.max_concurrent_requests)


# -- generate_outreach_drafts ------------------------------------------------


def test_generate_outreach_drafts_skips_leads_without_audit(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """A lead with no audit result should be skipped (nothing to base a draft on)."""
    mock_provider_cls = mocker.patch("app.ClaudeOutreachProvider")
    lead = Lead(business=_business(), audit=None)

    result = generate_outreach_drafts([lead], fast_settings)

    assert result[0].draft is None
    mock_provider_cls.return_value.generate_outreach.assert_not_called()


def test_generate_outreach_drafts_skips_leads_with_existing_draft(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """A lead that already has a draft (e.g. from a resumed checkpoint) should be skipped."""
    mock_provider_cls = mocker.patch("app.ClaudeOutreachProvider")
    existing_draft = OutreachDraft(subject="Hi", body="Already drafted.", generated_at=None)  # type: ignore[arg-type]
    lead = Lead(business=_business(), audit=_audit_result(), draft=existing_draft)

    generate_outreach_drafts([lead], fast_settings)

    mock_provider_cls.return_value.generate_outreach.assert_not_called()


def test_generate_outreach_drafts_generates_for_eligible_leads(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """A lead with an audit and no draft yet should get one generated."""
    mock_provider_cls = mocker.patch("app.ClaudeOutreachProvider")
    new_draft = OutreachDraft(subject="Hi", body="New draft.", generated_at=None)  # type: ignore[arg-type]
    mock_provider_cls.return_value.generate_outreach.return_value = new_draft
    lead = Lead(business=_business(), audit=_audit_result())

    result = generate_outreach_drafts([lead], fast_settings)

    assert result[0].draft == new_draft
    mock_provider_cls.return_value.generate_outreach.assert_called_once()


# -- Phase 8C: cost breakdown ------------------------------------------


def test_format_cost_breakdown_without_outreach() -> None:
    """Breakdown string should show only the Places cost when outreach is off."""
    text = format_cost_breakdown(max_results=10, generate_outreach=False)

    assert "Places search" in text
    assert "AI drafts" not in text
    assert "total" in text


def test_format_cost_breakdown_with_outreach() -> None:
    """Breakdown string should show both Places and AI cost when outreach is on."""
    text = format_cost_breakdown(max_results=10, generate_outreach=True)

    assert "Places search" in text
    assert "AI drafts" in text
    assert "total" in text


def test_format_cost_breakdown_total_matches_estimate_run_cost() -> None:
    """The breakdown's total should always match estimate_run_cost's number."""
    total = estimate_run_cost(max_results=10, generate_outreach=True)
    text = format_cost_breakdown(max_results=10, generate_outreach=True)

    assert f"${total:.2f}" in text


# -- Phase 8C: error_log collection --------------------------------------


def test_process_website_collects_fetch_error_when_error_log_provided() -> None:
    """A fetch failure should be appended to error_log when one is provided."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.side_effect = FetchError("network error")
    mock_auditor = MagicMock()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.return_value = None
    error_log: list[str] = []

    process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True, error_log)

    assert len(error_log) == 1
    assert "Test Biz" in error_log[0]
    assert "fetch failed" in error_log[0]


def test_process_website_collects_screenshot_error_when_error_log_provided() -> None:
    """A screenshot failure should be appended to error_log when one is provided."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.return_value = FetchResult(
        requested_url="https://biz.example",
        final_url="https://biz.example",
        status_code=200,
        html="<html></html>",
        content_type="text/html",
    )
    mock_auditor = MagicMock()
    mock_auditor.audit.return_value = _audit_result()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.side_effect = ScreenshotError("capture failed")
    error_log: list[str] = []

    process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True, error_log)

    assert len(error_log) == 1
    assert "screenshot failed" in error_log[0]


def test_process_website_no_error_log_by_default() -> None:
    """Omitting error_log should not raise, and should not require one (backward compatible)."""
    lead = Lead(business=_business())
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.side_effect = FetchError("network error")
    mock_auditor = MagicMock()
    mock_screenshot_engine = MagicMock()
    mock_screenshot_engine.capture.return_value = None

    result = process_website(lead, mock_fetcher, mock_auditor, mock_screenshot_engine, True)

    assert result.audit is None  # ran fine without an error_log


def test_generate_outreach_drafts_collects_errors(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """AI draft failures should be appended to error_log when one is provided."""
    from domain.exceptions import AIGenerationError

    mock_provider_cls = mocker.patch("app.ClaudeOutreachProvider")
    mock_provider_cls.return_value.generate_outreach.side_effect = AIGenerationError("boom")
    lead = Lead(business=_business(), audit=_audit_result())
    error_log: list[str] = []

    generate_outreach_drafts([lead], fast_settings, error_log=error_log)

    assert len(error_log) == 1
    assert "AI draft failed" in error_log[0]


# -- Phase 8C: progress callback ------------------------------------------


def test_process_leads_batch_invokes_progress_callback(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """on_progress should be called once per completed lead, with correct counts."""
    mocker.patch("app.SafeFetcher")
    mocker.patch("app.WebsiteAuditor")
    mocker.patch("app.PlaywrightScreenshotEngine")
    leads = [Lead(business=_business(website=None)) for _ in range(3)]
    progress_calls: list[tuple[int, int]] = []

    process_leads_batch(
        leads,
        fast_settings,
        run_audit=True,
        on_progress=lambda completed, total: progress_calls.append((completed, total)),
    )

    assert len(progress_calls) == 3
    assert progress_calls[-1] == (3, 3)  # last call reports full completion
    # every call's "total" should be the batch size
    assert all(total == 3 for _, total in progress_calls)


def test_process_leads_batch_no_progress_callback_by_default(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """Omitting on_progress should work fine (backward compatible with Phase 8B)."""
    mocker.patch("app.SafeFetcher")
    mocker.patch("app.WebsiteAuditor")
    mocker.patch("app.PlaywrightScreenshotEngine")
    leads = [Lead(business=_business(website=None))]

    result = process_leads_batch(leads, fast_settings, run_audit=True)

    assert len(result) == 1


# -- Phase 9 remediation: incremental checkpoint saves (mid-batch recovery) --
# PRODUCTION_READINESS.md Section 1/10 -- verifies that leads mutated by
# process_website are visible to an on_progress callback as each one
# completes, which is the mechanism render_run_controls relies on to
# checkpoint after every lead rather than only once at batch end.


def test_process_leads_batch_mutations_visible_to_progress_callback(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """Each lead's mutation (from process_website) must be visible by the time
    on_progress fires for it -- this is what makes per-lead checkpointing in
    render_run_controls correct (it reads `leads` inside the callback)."""
    mocker.patch("app.SafeFetcher")
    mock_auditor_cls = mocker.patch("app.WebsiteAuditor")
    mock_auditor_cls.return_value.audit.return_value = _audit_result()
    mocker.patch("app.PlaywrightScreenshotEngine")
    mocker.patch("app.SafeFetcher").return_value.fetch.return_value = FetchResult(
        requested_url="https://biz.example",
        final_url="https://biz.example",
        status_code=200,
        html="<html></html>",
        content_type="text/html",
    )
    lead = Lead(business=_business())
    audit_states_seen: list[bool] = []

    def _on_progress(completed: int, total: int) -> None:
        # By the time on_progress fires for a completed lead, that
        # lead's audit result must already be populated (proves the
        # checkpoint save in render_run_controls, which runs inside this
        # same callback, would capture real data, not stale/empty state).
        audit_states_seen.append(lead.audit is not None)

    process_leads_batch([lead], fast_settings, run_audit=True, on_progress=_on_progress)

    assert audit_states_seen == [True]


def test_render_run_controls_checkpoints_after_each_lead(
    fast_settings: Settings, mocker: MockerFixture
) -> None:
    """render_run_controls's on_progress callback must call CheckpointManager.save()
    once per completed lead, not just once at the end of the whole batch."""
    import app as app_module

    mocker.patch("app.st")
    mock_checkpoint_cls = mocker.patch("app.CheckpointManager")
    mock_checkpoint_instance = mock_checkpoint_cls.return_value
    mock_checkpoint_instance.exists.return_value = False
    mock_checkpoint_instance.load.return_value = None

    mocker.patch("app.generate_run_id", return_value="test-run-id")
    mock_places_cls = mocker.patch("app.PlacesClient")
    mock_places_cls.return_value.search_businesses.return_value = [
        _business(website=None),
        Business(place_id="p2", name="Biz Two", address="2 Main St", website=None),
    ]
    mocker.patch("app.SafeFetcher")
    mocker.patch("app.WebsiteAuditor")
    mocker.patch("app.PlaywrightScreenshotEngine")

    # Simulate: st.button returns True (Run Search clicked), no checkpoint
    # exists yet, st.status/st.progress return usable stand-ins.
    app_module.st.button.return_value = True
    app_module.st.status.return_value = MagicMock()
    app_module.st.progress.return_value = MagicMock()

    config = RunConfig(
        keyword="dentist",
        location="Karachi",
        radius_m=5000,
        max_results=2,
        run_audit=False,
        generate_outreach=False,
    )

    app_module.render_run_controls(config, fast_settings)

    # 1 save after search + 2 saves (one per lead, via on_progress) +
    # 1 save after the batch completes = 4 total saves for a 2-lead run.
    assert mock_checkpoint_instance.save.call_count == 4


# -- Phase 8C: final integration test (full pipeline, minus the Streamlit widget layer) --


def test_full_pipeline_integration(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """End-to-end: search -> process (audit+screenshot) -> AI drafts -> real Excel export.

    Exercises the actual wiring between every stage's function (not each
    in isolation), with only the external I/O boundaries mocked
    (Places API, website fetch, screenshot capture, Anthropic API). The
    Excel export is REAL (writes to tmp_path, then re-reads it) since
    that's pure local file I/O, not an external service.

    This is the closest thing to a full smoke test achievable in this
    sandbox, which has no live browser/display for a real `streamlit
    run` session -- see INTEGRATION_REPORT.md and API_SURFACE.md for
    that documented constraint.
    """
    config = RunConfig(
        keyword="dentist",
        location="Karachi",
        radius_m=5000,
        max_results=2,
        run_audit=True,
        generate_outreach=True,
    )

    mock_places_cls = mocker.patch("app.PlacesClient")
    mock_places_cls.return_value.search_businesses.return_value = [
        Business(place_id="p1", name="Biz One", address="1 Main St", website="https://one.example"),
        Business(place_id="p2", name="Biz Two", address="2 Main St", website=None),
    ]

    mock_fetcher_cls = mocker.patch("app.SafeFetcher")
    mock_fetcher_cls.return_value.fetch.return_value = FetchResult(
        requested_url="https://one.example",
        final_url="https://one.example",
        status_code=200,
        html="<html><head><title>Biz One</title></head><body>hi@one.example</body></html>",
        content_type="text/html",
    )

    mock_auditor_cls = mocker.patch("app.WebsiteAuditor")
    mock_auditor_cls.return_value.audit.return_value = _audit_result()

    mock_screenshot_cls = mocker.patch("app.PlaywrightScreenshotEngine")
    mock_screenshot_cls.return_value.capture.return_value = tmp_path / "p1.png"

    mock_ai_cls = mocker.patch("app.ClaudeOutreachProvider")
    mock_ai_cls.return_value.generate_outreach.return_value = OutreachDraft(
        subject="Quick idea", body="Hi Biz One, ...", generated_at=None  # type: ignore[arg-type]
    )

    # Stage 1: search
    businesses = search_businesses(config, fast_settings)
    assert len(businesses) == 2
    leads = [Lead(business=b) for b in businesses]

    # Stage 2: audit + screenshot (bounded parallel)
    progress_snapshots: list[tuple[int, int]] = []
    errors: list[str] = []
    leads = process_leads_batch(
        leads,
        fast_settings,
        config.run_audit,
        on_progress=lambda completed, total: progress_snapshots.append((completed, total)),
        error_log=errors,
    )
    assert progress_snapshots[-1] == (2, 2)
    assert errors == []  # both leads process cleanly in this scenario

    leads_by_id = {lead.business.place_id: lead for lead in leads}
    assert leads_by_id["p1"].audit is not None
    assert leads_by_id["p1"].audit.score == 85
    assert leads_by_id["p1"].contacts == ["hi@one.example"]
    assert leads_by_id["p2"].audit is None  # no website -> nothing to audit

    # Stage 3: AI drafts
    leads = generate_outreach_drafts(leads, fast_settings, error_log=errors)
    leads_by_id = {lead.business.place_id: lead for lead in leads}
    assert leads_by_id["p1"].draft is not None
    assert leads_by_id["p1"].draft.subject == "Quick idea"
    assert leads_by_id["p2"].draft is None  # no audit -> nothing to draft from

    # Stage 4: real Excel export
    output_path = tmp_path / "leads.xlsx"
    exporter = ExcelExporter()
    exporter.export(leads, output_path)

    assert output_path.exists()
    import openpyxl

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    assert sheet.max_row == 3  # header + 2 leads
    names = [sheet.cell(row=r, column=1).value for r in (2, 3)]
    assert set(names) == {"Biz One", "Biz Two"}
