"""LeadFlow AI — Streamlit dashboard entry point.

PHASE 8A SCOPE: application skeleton, UI layout, input forms, and
configuration/validation only. No orchestration (Places search, website
audit, screenshot capture, AI generation, export, or checkpointing) is
wired up yet — that is Phase 8B. This file is the only module in the
codebase permitted to import Streamlit (PRD Section 8, Claude Code
prompt hard rule #2).

Business logic that doesn't need Streamlit itself (input validation,
cost estimation) is kept in plain, independently-testable functions
below, separate from the thin widget-rendering code — so this logic can
be unit tested without spinning up a Streamlit session.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import streamlit as st

from ai.outreach_generator import ClaudeOutreachProvider
from api.base import BasePlacesClient
from api.open_places_client import OpenPlacesClient
from api.places_client import PlacesClient
from audit.website_audit import WebsiteAuditor
from checkpoint.manager import CheckpointManager, generate_run_id, get_incomplete_leads
from config.logging_config import get_logger
from config.settings import Settings, get_settings
from domain.exceptions import ConfigError, LeadFlowError
from domain.models import Business, Lead, RunConfig
from export.excel_exporter import ExcelExporter
from scraper.contact_extractor import extract_contacts
from scraper.fetcher import SafeFetcher
from screenshot.capture import PlaywrightScreenshotEngine

logger = get_logger(__name__)

_MIN_RADIUS_M = 100
_MAX_RADIUS_M = 50_000
_DEFAULT_RADIUS_M = 5_000
_SCREENSHOT_DIR = Path("data") / "exports" / "screenshots"

# Phase 8A placeholder cost constants -- rough, not yet sourced from real
# Google Places / Anthropic pricing pages. Refining this is explicitly
# Phase 8C scope ("cost estimate" polish item per your Phase 8C plan).
_ESTIMATED_PLACES_COST_PER_LEAD_USD = 0.017
_ESTIMATED_AI_COST_PER_DRAFT_USD = 0.01


def validate_and_build_run_config(
    *,
    keyword: str,
    location: str,
    radius_m: int,
    max_results: int,
    run_audit: bool,
    generate_outreach: bool,
    max_leads_per_run: int,
) -> RunConfig:
    """Validate raw form inputs and build a `RunConfig` (PRD Section 7.1).

    Pure function, no Streamlit dependency, so it's directly unit
    testable.

    Args:
        keyword: Business search keyword, e.g. "dentist".
        location: Search location, e.g. "Karachi, Pakistan".
        radius_m: Search radius in meters.
        max_results: Requested number of leads.
        run_audit: Whether the audit stage should run (Phase 8B).
        generate_outreach: Whether the AI outreach stage should run
            (Phase 8B).
        max_leads_per_run: The configured ceiling from `Settings`,
            enforced here in code, not just in the UI widget's bounds
            (PRD Section 7.1 -- "hard-enforced in code, not just the
            UI").

    Returns:
        A validated `RunConfig`.

    Raises:
        ValueError: If any input fails validation, with a message
            suitable for displaying directly to the user.
    """
    if not keyword or not keyword.strip():
        raise ValueError("Keyword is required.")
    if not location or not location.strip():
        raise ValueError("Location is required.")
    if not (_MIN_RADIUS_M <= radius_m <= _MAX_RADIUS_M):
        raise ValueError(f"Radius must be between {_MIN_RADIUS_M:,} and {_MAX_RADIUS_M:,} meters.")
    if not (1 <= max_results <= max_leads_per_run):
        raise ValueError(f"Max results must be between 1 and {max_leads_per_run}.")

    return RunConfig(
        keyword=keyword.strip(),
        location=location.strip(),
        radius_m=radius_m,
        max_results=max_results,
        run_audit=run_audit,
        generate_outreach=generate_outreach,
    )


def estimate_run_cost(max_results: int, generate_outreach: bool) -> float:
    """Estimate the rough USD cost of a run, before it starts.

    PRD Section 7.1: "dashboard shows estimated cost... so the user
    confirms before spending." Uses placeholder per-unit cost constants
    (see module-level comment) -- not yet sourced from live, current
    Google Places / Anthropic pricing pages; refining the constants
    against real pricing remains a follow-up beyond this dashboard's
    scope, tracked in PROJECT_STATE.md.

    Args:
        max_results: Number of leads the run will process.
        generate_outreach: Whether the AI outreach stage is enabled
            (adds per-lead AI cost).

    Returns:
        Estimated total cost in USD, rounded to 2 decimal places.
    """
    total = max_results * _ESTIMATED_PLACES_COST_PER_LEAD_USD
    if generate_outreach:
        total += max_results * _ESTIMATED_AI_COST_PER_DRAFT_USD
    return round(total, 2)


def format_cost_breakdown(max_results: int, generate_outreach: bool) -> str:
    """Format a per-stage cost breakdown string for display (Phase 8C).

    Purely a presentation helper around `estimate_run_cost` -- does not
    change the underlying estimate logic or introduce a new cost model.

    Args:
        max_results: Number of leads the run will process.
        generate_outreach: Whether the AI outreach stage is enabled.

    Returns:
        A short, human-readable breakdown string.
    """
    places_cost = round(max_results * _ESTIMATED_PLACES_COST_PER_LEAD_USD, 2)
    parts = [f"Places search: ~${places_cost:.2f}"]
    if generate_outreach:
        ai_cost = round(max_results * _ESTIMATED_AI_COST_PER_DRAFT_USD, 2)
        parts.append(f"AI drafts: ~${ai_cost:.2f}")
    total = estimate_run_cost(max_results, generate_outreach)
    return " + ".join(parts) + f" = ~${total:.2f} total (rough estimate)"


def render_sidebar(settings: Settings) -> RunConfig | None:
    """Render the search/configuration sidebar form.

    Args:
        settings: Validated application settings (for `max_leads_per_run`
            and the estimated-cost preview).

    Returns:
        The last validated `RunConfig`, persisted in
        `st.session_state["validated_config"]` across reruns -- not just
        on the exact render where "Validate Search" was clicked. This
        matters because `render_run_controls`'s "Run Search" button lives
        outside this `st.form` and triggers its own script rerun; without
        persisting the config, that rerun would see `submitted=False`
        here, `render_sidebar` would return `None`, and the whole page
        would reset to the "enter search criteria" message instead of
        actually running the search (Phase 9 remediation bug -- see
        CHANGELOG.md).
    """
    st.sidebar.header("Search Criteria")

    with st.sidebar.form("search_form"):
        keyword = st.text_input("Business keyword", placeholder="e.g. dentist")
        location = st.text_input("Location", placeholder="e.g. Karachi, Pakistan")
        radius_m = st.slider(
            "Search radius (meters)",
            min_value=_MIN_RADIUS_M,
            max_value=_MAX_RADIUS_M,
            value=_DEFAULT_RADIUS_M,
            step=100,
        )
        if settings.places_provider == "google":
            st.caption(
                "Note: with PLACES_PROVIDER=google, radius is validated but not "
                "applied to narrow search results (Google Places Text Search "
                "is keyword+location text only -- results are scoped by the "
                "location text alone). Switch to the default openplaces "
                "provider for radius-scoped search."
            )
        max_results = st.number_input(
            "Max results",
            min_value=1,
            max_value=settings.max_leads_per_run,
            value=min(10, settings.max_leads_per_run),
            step=1,
        )
        run_audit = st.checkbox("Run website audit", value=True)
        generate_outreach = st.checkbox("Generate AI outreach drafts", value=True)

        st.caption(format_cost_breakdown(int(max_results), generate_outreach))

        submitted = st.form_submit_button("Validate Search")

    if submitted:
        try:
            config = validate_and_build_run_config(
                keyword=keyword,
                location=location,
                radius_m=radius_m,
                max_results=int(max_results),
                run_audit=run_audit,
                generate_outreach=generate_outreach,
                max_leads_per_run=settings.max_leads_per_run,
            )
        except ValueError as exc:
            st.sidebar.error(str(exc))
            logger.info("run_config_validation_failed", extra={"error": str(exc)})
            st.session_state["validated_config"] = None
        else:
            st.session_state["validated_config"] = config
            st.sidebar.success("Search criteria validated.")
            logger.info(
                "run_config_validated",
                extra={"keyword": config.keyword, "location": config.location},
            )

    stored_config: RunConfig | None = st.session_state.get("validated_config")
    return stored_config


def _build_places_client(settings: Settings) -> BasePlacesClient:
    """Construct the configured places-search provider.

    `app.py` is the only place that constructs concrete `BasePlacesClient`
    implementations (Dependency Inversion, PRD Section 8). Which provider
    is built is controlled entirely by `settings.places_provider`:

    - "openplaces" (default): `OpenPlacesClient` — free, no billing
      account, 19-country coverage.
    - "google": `PlacesClient` — Google Places API (New), requires a
      billed Google Cloud project, worldwide coverage.

    Args:
        settings: Validated application settings.

    Returns:
        The configured `BasePlacesClient` implementation.

    Raises:
        ConfigError: If the required API key for the selected provider
            is not set.
    """
    if settings.places_provider == "google":
        return PlacesClient(settings=settings)
    return OpenPlacesClient(settings=settings)


def search_businesses(config: RunConfig, settings: Settings) -> list[Business]:
    """Search for businesses via the configured places provider.

    Phase 8B, integration step 1/8. Thin wrapper around
    `BasePlacesClient.search_businesses` so `app.py` stays the only place
    that constructs concrete implementations (Dependency Inversion, PRD
    Section 8).

    Args:
        config: The validated run configuration.
        settings: Validated application settings.

    Returns:
        The list of businesses found.

    Raises:
        PlacesAPIError: If the search fails after retries.
        ConfigError: If the required API key for the selected provider
            is not set.
    """
    client = _build_places_client(settings)
    return client.search_businesses(config)


def process_website(
    lead: Lead,
    fetcher: SafeFetcher,
    auditor: WebsiteAuditor,
    screenshot_engine: PlaywrightScreenshotEngine,
    run_audit: bool,
    error_log: list[str] | None = None,
) -> Lead:
    """Fetch a lead's website, extract contacts, audit it, and screenshot it.

    Phase 8B, integration step 5/8 (business logic unchanged since).
    Phase 8C addition: an optional `error_log` list to collect
    human-readable failure messages for UI display -- pure observability,
    no change to what is fetched/audited/captured or how failures are
    handled (still logged via `logger` and swallowed either way).

    Args:
        lead: The lead whose website should be processed.
        fetcher: The `SafeFetcher` instance to use.
        auditor: The `WebsiteAuditor` instance to use.
        screenshot_engine: The `PlaywrightScreenshotEngine` instance to use.
        run_audit: Whether the audit/contact-extraction stage was requested.
        error_log: If provided, human-readable failure messages are
            appended here (Phase 8C -- for display in the UI's status
            log). Defaults to `None` (no collection), preserving the
            exact Phase 8B behavior when omitted.

    Returns:
        The same lead, with `contacts`, `audit`, and `screenshot_path`
        populated as each stage succeeds.
    """
    if not lead.business.website:
        return lead

    fetch_result = None
    if run_audit:
        try:
            fetch_result = fetcher.fetch(lead.business.website)
        except LeadFlowError as exc:
            logger.info(
                "website_fetch_failed",
                extra={"business": lead.business.name, "error": str(exc)},
            )
            if error_log is not None:
                error_log.append(f"{lead.business.name}: fetch failed -- {exc}")

    if fetch_result is not None:
        lead.contacts = extract_contacts(fetch_result.html)
        try:
            lead.audit = auditor.audit(lead.business.website, fetch_result.html)
        except LeadFlowError as exc:
            logger.info(
                "website_audit_failed",
                extra={"business": lead.business.name, "error": str(exc)},
            )
            if error_log is not None:
                error_log.append(f"{lead.business.name}: audit failed -- {exc}")

    try:
        output_path = _SCREENSHOT_DIR / f"{lead.business.place_id}.png"
        lead.screenshot_path = screenshot_engine.capture(lead.business.website, output_path)
    except LeadFlowError as exc:
        logger.info(
            "screenshot_capture_failed",
            extra={"business": lead.business.name, "error": str(exc)},
        )
        if error_log is not None:
            error_log.append(f"{lead.business.name}: screenshot failed -- {exc}")

    return lead


def process_leads_batch(
    leads: list[Lead],
    settings: Settings,
    run_audit: bool,
    on_progress: Callable[[int, int], None] | None = None,
    error_log: list[str] | None = None,
) -> list[Lead]:
    """Run the audit + screenshot stage for every lead, bounded in parallel.

    Implements the concurrency strategy resolved in ADR-0002: a bounded
    `ThreadPoolExecutor` (sized from `settings.max_concurrent_requests`)
    processes multiple leads' audit+screenshot work simultaneously.

    Phase 8C change: switched from `executor.map()` to
    `executor.submit()` + `as_completed()` so progress can be reported
    as each lead finishes, rather than only once the whole batch
    completes. This is an implementation-detail change for UI
    observability -- the concurrency strategy itself (bounded
    `ThreadPoolExecutor`, same `max_workers` sizing) is unchanged from
    Phase 8B and still matches ADR-0002 exactly.

    Args:
        leads: The leads to process (already have `business` populated).
        settings: Validated application settings.
        run_audit: Whether the audit/contact-extraction stage was requested.
        on_progress: Optional callback invoked as `on_progress(completed,
            total)` after each lead finishes (Phase 8C, for a live
            progress bar). Defaults to `None` (no callback).
        error_log: Optional list to collect human-readable failure
            messages (Phase 8C, for UI display). Defaults to `None`.

    Returns:
        The processed leads. Order is NOT guaranteed to match the input
        order (results arrive as each thread completes) -- callers that
        need stable ordering should re-sort by a stable key (e.g.
        `business.place_id`), as `render_run_controls` already does.
    """
    fetcher = SafeFetcher(settings=settings)
    auditor = WebsiteAuditor()
    screenshot_engine = PlaywrightScreenshotEngine(settings=settings)

    total = len(leads)
    completed = 0
    results: list[Lead] = []

    with ThreadPoolExecutor(max_workers=settings.max_concurrent_requests) as executor:
        futures = {
            executor.submit(
                process_website, lead, fetcher, auditor, screenshot_engine, run_audit, error_log
            ): lead
            for lead in leads
        }
        for future in as_completed(futures):
            results.append(future.result())
            completed += 1
            if on_progress is not None:
                on_progress(completed, total)

    return results


def generate_outreach_drafts(
    leads: list[Lead], settings: Settings, error_log: list[str] | None = None
) -> list[Lead]:
    """Generate AI outreach drafts for leads that have audit results.

    Phase 8B, integration step 7/8 (business logic unchanged since).
    Phase 8C addition: optional `error_log` for UI display, same pattern
    as `process_website` -- pure observability, no behavior change.

    Runs sequentially, not thread-pooled -- ADR-0002 explicitly scopes
    bounded parallelism to "the audit + screenshot stage" only. AI
    generation is a separate, cost-sensitive stage (each call costs
    money) kept sequential by deliberate choice, not an oversight.

    Args:
        leads: The leads to generate drafts for.
        settings: Validated application settings.
        error_log: If provided, human-readable failure messages are
            appended here (Phase 8C). Defaults to `None`.

    Returns:
        The same leads, with `draft` populated for any lead that has an
        audit result and doesn't already have a draft.
    """
    provider = ClaudeOutreachProvider(settings=settings)
    for lead in leads:
        if lead.draft is not None or lead.audit is None:
            continue
        try:
            lead.draft = provider.generate_outreach(lead.business, lead.audit)
        except LeadFlowError as exc:
            logger.info(
                "ai_draft_failed",
                extra={"business": lead.business.name, "error": str(exc)},
            )
            if error_log is not None:
                error_log.append(f"{lead.business.name}: AI draft failed -- {exc}")
    return leads


def render_run_controls(config: RunConfig, settings: Settings) -> list[Lead] | None:
    """Render the run controls area and execute the pipeline if triggered.

    Phase 8C polish (no new business logic vs. Phase 8B): a real,
    incrementally-updating progress bar during the audit/screenshot
    stage; an explicit choice between resuming an existing checkpoint or
    discarding it and starting fresh; and collected per-lead error
    messages surfaced in the UI instead of only the log file.

    Args:
        config: The validated run configuration.
        settings: Validated application settings.

    Returns:
        A list of `Lead` objects if a run was triggered this render,
        otherwise `None`.
    """
    st.subheader("Run")
    st.json(
        {
            "keyword": config.keyword,
            "location": config.location,
            "radius_m": config.radius_m,
            "max_results": config.max_results,
            "run_audit": config.run_audit,
            "generate_outreach": config.generate_outreach,
        }
    )

    checkpoint_manager = CheckpointManager()
    run_id = generate_run_id(config)
    run_triggered = False
    start_fresh = False

    if checkpoint_manager.exists(run_id):
        st.info(f"A previous run matching this search exists (run_id={run_id}).")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Resume Previous Run", type="primary"):
                run_triggered = True
        with col2:
            if st.button("Start Fresh (discard checkpoint)"):
                run_triggered = True
                start_fresh = True
    else:
        run_triggered = st.button("Run Search", type="primary")

    if not run_triggered:
        return None

    run_errors: list[str] = []

    if start_fresh:
        checkpoint_manager.delete(run_id)

    existing_leads = None if start_fresh else checkpoint_manager.load(run_id)
    if existing_leads is not None:
        st.info(f"Resuming previous run -- {len(existing_leads)} leads already tracked.")
        leads = existing_leads
        leads_to_process = get_incomplete_leads(leads, config)
    else:
        status = st.status("Searching Google Places...", expanded=True)
        try:
            businesses = search_businesses(config, settings)
        except LeadFlowError as exc:
            status.update(label="Search failed", state="error")
            st.error(f"Search failed: {exc}")
            logger.error("places_search_failed", extra={"error": str(exc)})
            return None
        status.update(label=f"Found {len(businesses)} businesses.", state="complete")
        leads = [Lead(business=b) for b in businesses]
        leads_to_process = leads
        checkpoint_manager.save(run_id, leads)

    if leads_to_process:
        progress_bar = st.progress(0, text=f"Processing 0/{len(leads_to_process)} websites...")

        def _update_progress(completed: int, total: int) -> None:
            progress_bar.progress(
                completed / total, text=f"Processing {completed}/{total} websites..."
            )
            # Phase 9 remediation (PRODUCTION_READINESS.md Section 1/10):
            # checkpoint after EVERY lead completion, not just once at the
            # end of the whole batch. `leads_to_process`'s Lead objects
            # are the SAME objects referenced in `leads` (process_website
            # mutates them in place), so `leads` already reflects every
            # completed lead's data at this point -- closes the mid-batch
            # data-loss window an interruption could previously hit.
            checkpoint_manager.save(run_id, leads)

        processed = process_leads_batch(
            leads_to_process,
            settings,
            config.run_audit,
            on_progress=_update_progress,
            error_log=run_errors,
        )
        progress_bar.progress(1.0, text=f"Done -- {len(leads_to_process)} websites processed.")

        processed_by_id = {lead.business.place_id: lead for lead in processed}
        leads = [processed_by_id.get(lead.business.place_id, lead) for lead in leads]
        checkpoint_manager.save(run_id, leads)
    else:
        st.info("All leads already fully processed in the resumed checkpoint.")

    if config.generate_outreach:
        with st.spinner("Generating AI outreach drafts..."):
            leads = generate_outreach_drafts(leads, settings, error_log=run_errors)
        checkpoint_manager.save(run_id, leads)

    if run_errors:
        st.warning(
            f"{len(run_errors)} issue(s) occurred during this run "
            "(shown in the status log below) -- affected leads may have partial data."
        )
    st.session_state["run_errors"] = run_errors

    return leads


def render_results(leads: list[Lead] | None) -> None:
    """Render the results table, filters, and export-to-Excel button.

    Phase 8B, integration step 8/8: `ExcelExporter` wired up -- the
    export button now produces a real downloadable `.xlsx` file. Column
    set matches `export.excel_exporter._HEADERS` (Phase 5) so the live
    table and the exported file stay visually consistent. Further UI
    polish (nicer empty states, richer error surfacing) is Phase 8C
    scope.

    Args:
        leads: The leads to display, or `None`/empty if no run has
            completed yet.
    """
    st.subheader("Results")

    if not leads:
        st.caption("Results will appear here after running a search.")
        st.dataframe(
            {
                "Name": [],
                "Address": [],
                "Phone": [],
                "Website": [],
                "Rating": [],
                "Audit Score": [],
            },
            use_container_width=True,
        )
        st.button("Export to Excel", disabled=True, help="Run a search first.")
        return

    filter_col1, filter_col2, filter_col3 = st.columns(3)
    with filter_col1:
        min_rating = st.slider("Minimum rating", 0.0, 5.0, 0.0)
    with filter_col2:
        has_website_only = st.checkbox("Has website only")
    with filter_col3:
        min_audit_score = st.slider("Minimum audit score", 0, 100, 0)

    filtered = [
        lead
        for lead in leads
        if (lead.business.rating or 0.0) >= min_rating
        and (not has_website_only or lead.business.website)
        and (lead.audit.score if lead.audit else 0) >= min_audit_score
    ]

    st.dataframe(
        {
            "Name": [lead.business.name for lead in filtered],
            "Address": [lead.business.address for lead in filtered],
            "Phone": [lead.business.phone or "" for lead in filtered],
            "Website": [lead.business.website or "" for lead in filtered],
            "Rating": [lead.business.rating for lead in filtered],
            "Audit Score": [lead.audit.score if lead.audit else None for lead in filtered],
        },
        use_container_width=True,
    )

    if st.button("Export to Excel", disabled=not filtered):
        exporter = ExcelExporter()
        output_path = Path("data") / "exports" / "leads.xlsx"
        try:
            exporter.export(filtered, output_path)
        except LeadFlowError as exc:
            st.error(f"Export failed: {exc}")
            logger.error("export_failed_in_app", extra={"error": str(exc)})
            return

        with output_path.open("rb") as f:
            st.download_button(
                "Download leads.xlsx",
                data=f.read(),
                file_name="leads.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )


def render_status_log() -> None:
    """Render the collapsible status/log panel (PRD Section 7 dashboard spec).

    Phase 8C: now shows the actual errors collected from the most recent
    run (via `st.session_state["run_errors"]`), instead of a static
    placeholder message.
    """
    with st.expander("Status log", expanded=False):
        errors = st.session_state.get("run_errors")
        if not errors:
            st.caption("No issues logged. Errors from the most recent run will appear here.")
            return
        for message in errors:
            st.error(message)


def main() -> None:
    """Application entry point."""
    st.set_page_config(page_title="LeadFlow AI", layout="wide")
    st.title("LeadFlow AI")
    st.caption("Find local business leads, audit their websites, and draft personalized outreach.")

    try:
        settings = get_settings()
    except ConfigError as exc:
        st.error(
            "Configuration error -- check your .env file against .env.example. " f"Details: {exc}"
        )
        logger.error("app_startup_config_error", extra={"error": str(exc)})
        return

    config = render_sidebar(settings)

    if config is not None:
        leads = render_run_controls(config, settings)
        if leads is not None:
            st.session_state["leads"] = leads
    else:
        st.info("Enter search criteria in the sidebar and click **Validate Search** to begin.")

    render_results(st.session_state.get("leads"))
    render_status_log()


if __name__ == "__main__":
    main()
