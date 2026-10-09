# LeadFlow AI — API Surface

**Generated:** Phase 8C completion (2026-08-04)
**Method:** Every signature below was extracted directly from the source
via Python's `ast` module — not transcribed by hand — so it cannot drift
from the real code. This is the permanent, canonical reference for every
public class and function in the codebase. **Update this file whenever a
public signature changes**, in the same pass as the phase that changes it.

Private members (prefixed `_`) are omitted — this document covers the
public contract only, i.e. what any other module (or a future developer)
is meant to call.

---

## domain/models.py — Phase 1

| Class | Purpose | Fields |
|---|---|---|
| `Business` (frozen dataclass) | A business discovered via Google Places | `place_id: str`, `name: str`, `address: str`, `phone: str \| None`, `website: str \| None`, `rating: float \| None`, `review_count: int \| None` |
| `AuditResult` (frozen dataclass) | Website audit outcome (PRD 9.2) | `url: str`, `has_https/has_title/has_meta_desc/has_contact_page/has_social_links/has_cta/mobile_friendly: bool`, `score: int` |
| `OutreachDraft` (frozen dataclass) | AI-generated outreach email | `subject: str`, `body: str`, `generated_at: datetime` |
| `Lead` (mutable dataclass) | Combined business + audit + screenshot + draft | `business: Business`, `audit: AuditResult \| None`, `screenshot_path: Path \| None`, `draft: OutreachDraft \| None`, `contacts: list[str]` |
| `RunConfig` (frozen dataclass) | User search parameters | `keyword: str`, `location: str`, `radius_m: int`, `max_results: int`, `run_audit: bool = True`, `generate_outreach: bool = True` |

**Exceptions:** None raised (pure data containers).

---

## domain/exceptions.py — Phase 1

| Class | Inherits | Purpose |
|---|---|---|
| `LeadFlowError` | `Exception` | Base for every custom exception in the codebase |
| `ConfigError` | `LeadFlowError` | Missing/invalid configuration |
| `PlacesAPIError` | `LeadFlowError` | Google Places API failure |
| `FetchError` | `LeadFlowError` | Website fetch failure |
| `SSRFBlockedError` | `FetchError` | Fetch target blocked by SSRF protection |
| `AuditError` | `LeadFlowError` | Website audit failure |
| `ScreenshotError` | `LeadFlowError` | Screenshot capture failure |
| `AIGenerationError` | `LeadFlowError` | AI draft generation failure |
| `ExportError` | `LeadFlowError` | Excel export failure |

---

## config/settings.py — Phase 1

### `class Settings(BaseSettings)`
Validated application configuration, loaded from `.env`/environment.
**Inputs:** environment variables (see `.env.example`). **Outputs:** none
(a data object). **Exceptions:** `pydantic.ValidationError` internally,
wrapped by `get_settings()` below.

**Key fields:** `google_places_api_key`, `anthropic_api_key`, `log_level`,
`request_timeout_seconds`, `places_rate_limit_per_sec`,
`max_concurrent_requests`, `max_leads_per_run`, `max_response_size_mb`,
`screenshot_retention_days`, `user_agent`, `retry_attempts`,
`retry_multiplier`, `retry_max_wait`.

### `def get_settings() -> Settings`
- **Purpose:** Load, validate, and cache application settings (singleton via `lru_cache`).
- **Inputs:** none (reads environment).
- **Outputs:** a validated `Settings` instance.
- **Exceptions:** `ConfigError` if required vars are missing or invalid.

---

## config/logging_config.py — Phase 1

### `def configure_logging(level: str = "INFO") -> None`
- **Purpose:** Set up console + rotating file logging (idempotent).
- **Inputs:** `level` — logging level name.
- **Outputs:** none (side effect: configures the root logger).
- **Exceptions:** `ValueError` if `level` is invalid.

### `def get_logger(name: str) -> logging.Logger`
- **Purpose:** Get a module-level logger, auto-configuring on first use.
- **Inputs:** `name` — typically `__name__`.
- **Outputs:** a standard library `Logger`.
- **Exceptions:** none.

---

## config/retry.py — Phase 4

### `def build_retryer(settings: Settings, is_retryable: Callable[[BaseException], bool]) -> Retrying`
- **Purpose:** Build a shared `tenacity` retry policy from `Settings` (ADR-0006).
- **Inputs:** `settings`; `is_retryable` — predicate deciding which exceptions to retry.
- **Outputs:** a configured `tenacity.Retrying` instance.
- **Exceptions:** none directly (re-raises whatever the wrapped callable raised, after retries exhausted).
- **Consumers:** `api/places_client.py`, `scraper/fetcher.py` (own local copies, pre-dating this helper), `screenshot/capture.py`, `ai/outreach_generator.py` (both via this shared function).

---

## api/places_models.py — Phase 2

`RawDisplayName`, `RawPlace`, `SearchTextResponse` — pydantic models mirroring Google Places API (New) JSON exactly. Internal to `api/`; not intended for use outside `places_client.py`. See module docstring for field-by-field mapping.

## api/places_client.py — Phase 2

### `class PlacesClient`
- **`__init__(self, settings: Settings | None = None, session: requests.Session | None = None) -> None`** — constructor-injectable for testing.
- **`search_businesses(self, config: RunConfig) -> list[Business]`**
  - **Purpose:** Text Search (New), paginated, up to `config.max_results`.
  - **Exceptions:** `PlacesAPIError` on failure or unparseable response.
- **`get_place_details(self, place_id: str) -> Business`**
  - **Purpose:** Place Details (New) single-place lookup.
  - **Exceptions:** `PlacesAPIError`.

---

## scraper/fetcher.py — Phase 3

### `class FetchResult` (frozen dataclass)
`requested_url`, `final_url`, `status_code`, `html`, `content_type`.

### `class SafeFetcher`
- **`__init__(self, settings: Settings | None = None, session: requests.Session | None = None) -> None`**
- **`fetch(self, url: str) -> FetchResult`**
  - **Purpose:** SSRF-guarded fetch — the sole choke point for outbound requests to arbitrary websites (ADR-0005).
  - **Exceptions:** `SSRFBlockedError` (blocked scheme/IP), `FetchError` (DNS failure, timeout, oversized response, exhausted retries).

---

## scraper/contact_extractor.py — Phase 3

- **`extract_emails(html: str) -> list[str]`** — deduplicated email addresses from visible text.
- **`extract_phone_numbers(html: str) -> list[str]`** — deduplicated phone-like strings from visible text.
- **`extract_contacts(html: str) -> list[str]`** — combined emails + phones; primary entry point.

**Inputs:** already-fetched HTML (never fetches itself). **Exceptions:** none — always returns a list, possibly empty.

---

## audit/base.py — Phase 3

### `class BaseAuditor(ABC)`
- **`audit(self, url: str, html: str) -> AuditResult`** (abstract) — interface every auditor implementation must satisfy.

## audit/website_audit.py — Phase 3

### `class WebsiteAuditor(BaseAuditor)`
- **`audit(self, url: str, html: str) -> AuditResult`**
  - **Purpose:** Score a website on 7 checks (PRD 9.2 weighted formula).
  - **Exceptions:** `AuditError` if HTML cannot be parsed.

---

## screenshot/base.py — Phase 4

### `class BaseScreenshotEngine(ABC)`
- **`capture(self, url: str, output_path: Path) -> Path | None`** (abstract).

## screenshot/capture.py — Phase 4

### `class PlaywrightScreenshotEngine(BaseScreenshotEngine)`
- **`__init__(self, settings: Settings | None = None) -> None`**
- **`capture(self, url: str, output_path: Path) -> Path | None`**
  - **Purpose:** Full-page PNG screenshot via headless Chromium.
  - **Exceptions:** `SSRFBlockedError` (initial-URL-only check, ADR-0007), `ScreenshotError` (timeout, DNS failure, save failure).

---

## export/base.py — Phase 5

### `class BaseExporter(ABC)`
- **`export(self, leads: list[Lead], output_path: Path) -> Path`** (abstract).

## export/excel_exporter.py — Phase 5

### `class ExcelExporter(BaseExporter)`
- **`export(self, leads: list[Lead], output_path: Path) -> Path`**
  - **Purpose:** Write a formatted `.xlsx` with hyperlinks and auto-sized columns.
  - **Exceptions:** `ExportError`.

---

## ai/base.py — Phase 6

### `class BaseAIProvider(ABC)`
- **`generate_outreach(self, business: Business, audit: AuditResult) -> OutreachDraft`** (abstract).

## ai/prompts.py — Phase 6

- **`build_outreach_prompt(business: Business, audit: AuditResult) -> str`** — builds the user-turn prompt, wrapping business data in an explicit untrusted-data block (PRD 16.4). Also exports `SYSTEM_PROMPT: str` and `COMPLIANCE_FOOTER: str` as module-level constants.

## ai/outreach_generator.py — Phase 6

### `class ClaudeOutreachProvider(BaseAIProvider)`
- **`__init__(self, settings: Settings | None = None, client: anthropic.Anthropic | None = None) -> None`**
- **`generate_outreach(self, business: Business, audit: AuditResult) -> OutreachDraft`**
  - **Purpose:** Generate a draft via the Anthropic Claude API; compliance footer always appended in code.
  - **Exceptions:** `AIGenerationError` (API failure after retries, or unparseable response).

---

## checkpoint/manager.py — Phase 7

- **`generate_run_id(config: RunConfig) -> str`** — deterministic 16-char ID from search params.
- **`get_incomplete_leads(leads: list[Lead], config: RunConfig) -> list[Lead]`** — filters to leads still needing a requested stage.
- **`class CheckpointError(LeadFlowError)`** — checkpoint I/O failure (see PROJECT_STATE.md for why it's not in `domain/exceptions.py`).
- **`class CheckpointManager`**
  - **`__init__(self, checkpoint_dir: Path = data/checkpoints) -> None`**
  - **`save(self, run_id: str, leads: list[Lead]) -> Path`** — Exceptions: `CheckpointError`.
  - **`load(self, run_id: str) -> list[Lead] | None`** — returns `None` if no checkpoint exists (not an error). Exceptions: `CheckpointError` if a checkpoint exists but is corrupt.
  - **`exists(self, run_id: str) -> bool`**
  - **`delete(self, run_id: str) -> None`**

---

## app.py — Phase 8A/8B/8C (orchestration root — the only file permitted to import Streamlit)

| Function | Phase | Purpose | Exceptions |
|---|---|---|---|
| `validate_and_build_run_config(*, keyword, location, radius_m, max_results, run_audit, generate_outreach, max_leads_per_run) -> RunConfig` | 8A | Validate raw form inputs (PRD 7.1) | `ValueError` |
| `estimate_run_cost(max_results: int, generate_outreach: bool) -> float` | 8A | Rough pre-run USD cost estimate | none |
| `format_cost_breakdown(max_results: int, generate_outreach: bool) -> str` | 8C | Per-stage cost breakdown string for display (presentation-only, wraps `estimate_run_cost`) | none |
| `render_sidebar(settings: Settings) -> RunConfig \| None` | 8A | Render the search form | none (UI errors shown via `st.error`) |
| `search_businesses(config: RunConfig, settings: Settings) -> list[Business]` | 8B | Thin wrapper over `PlacesClient` | `PlacesAPIError` |
| `process_website(lead, fetcher, auditor, screenshot_engine, run_audit, error_log=None) -> Lead` | 8B (signature extended 8C) | Fetch + contacts + audit + screenshot for one lead; `error_log` (Phase 8C, optional) collects human-readable failure messages for UI display | none (per-stage failures logged, swallowed, and optionally collected) |
| `process_leads_batch(leads, settings, run_audit, on_progress=None, error_log=None) -> list[Lead]` | 8B (signature extended 8C) | Bounded-parallel batch via `ThreadPoolExecutor` (ADR-0002); Phase 8C switched internals from `.map()` to `.submit()`+`as_completed()` for incremental progress reporting via `on_progress(completed, total)` — concurrency strategy itself unchanged | none |
| `generate_outreach_drafts(leads, settings, error_log=None) -> list[Lead]` | 8B (signature extended 8C) | Sequential AI draft generation; `error_log` (Phase 8C, optional) | none (per-lead failures logged, swallowed, and optionally collected) |
| `render_run_controls(config, settings) -> list[Lead] \| None` | 8B (rewritten 8C) | Run/resume controls, live progress bar, explicit resume-vs-start-fresh choice, error summary | none |
| `render_results(leads: list[Lead] \| None) -> None` | 8B | Results table, filters, Excel export + download | none |
| `render_status_log() -> None` | 8A (renamed + made functional 8C) | Status log panel — now shows actual collected run errors from `st.session_state["run_errors"]` instead of a static placeholder | none |
| `main() -> None` | 8A | Application entry point | none |

**Backward compatibility note (Phase 8C):** every new parameter added to an existing Phase 8B function (`error_log`, `on_progress`) is optional with a default of `None`, so all Phase 8B call sites and tests continued working unmodified — this was a signature *extension*, not a breaking change.

---

## How to Regenerate

Every signature above was produced by walking each file's AST
(`ast.parse` + inspecting `ClassDef`/`FunctionDef` nodes), not typed by
hand. Re-run the same extraction after any phase that changes a public
signature, and update the affected section(s) of this file in that
phase's documentation cascade.
