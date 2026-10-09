# LeadFlow AI — Changelog

All notable changes to this project are recorded here, per phase, per the
project's phase-discipline process. Newest entries at the top.

---

## Post-v1.0 — OpenPlacesAPI Integration + Session-State Bug Fix

**Date:** 2026-08-21

**Why:** Google Cloud billing verification repeatedly failed
(`OR_BACR2`) for the deploying user, blocking `PLACES_PROVIDER=google`
entirely regardless of card or account used. Added a free, no-billing
alternative provider.

**Files Created:**
- `api/base.py` — `BasePlacesClient` abstract interface (Dependency Inversion, matches existing `Base*` pattern).
- `api/open_places_client.py` — `OpenPlacesClient`, backed by Open Places API (Overture Places data) + OpenStreetMap Nominatim geocoding. No billing account required.
- `tests/test_open_places_client.py` — 12 new tests, all HTTP calls mocked.

**Files Modified:**
- `config/settings.py` — added `places_provider` (default `"openplaces"`), `open_places_api_key`; `google_places_api_key` is now optional (required only when `places_provider="google"`).
- `api/places_client.py` — `PlacesClient` now implements `BasePlacesClient`; validates `google_places_api_key` presence at construction (`ConfigError` if missing) instead of at settings-load time.
- `app.py` — added `_build_places_client()` factory selecting the configured provider; radius-limitation UI caption now only shown for `places_provider="google"`.
- `.env.example`, `README.md` — documented the new provider setting and Open Places API signup.

**Bug found & fixed during live testing (not part of the OpenPlacesAPI work, pre-existing):**
`render_sidebar()`'s validated `RunConfig` was returned directly from the
function, not persisted anywhere. The "Run Search" button in
`render_run_controls()` lives outside the sidebar `st.form` and triggers
its own Streamlit script rerun; on that rerun `st.form_submit_button`
("Validate Search") reports `submitted=False` since it wasn't clicked
that render, so `render_sidebar()` returned `None`, and `main()` fell
back to the "Enter search criteria..." message instead of running the
search — clicking "Run Search" appeared to silently do nothing. Fixed
by persisting the validated config in `st.session_state["validated_config"]`
on submit and returning it on every subsequent render.

**Tests:** 244/244 passing (was 232). mypy --strict, ruff, black, pip-audit all clean.

---

## Phase 9 — Testing & CI

**Date:** 2026-08-06

**Files Created:**
- `PRODUCTION_READINESS.md` — 15-section audit (technical debt, security, SSRF, prompt injection, dependencies, performance, scalability, error handling, logging, recovery, configuration, testing gaps, mocked-vs-real validation, deployment readiness, risk matrix).
- `pyproject.toml` — consolidated project metadata + black/ruff/mypy/pytest/coverage config, replacing ad-hoc CLI flags used throughout Phases 1-8.
- `.github/workflows/ci.yml` — GitHub Actions CI (lint/type-check/test job + a separate Playwright real-browser-launch smoke test job, since GitHub-hosted runners have real internet access unlike this project's dev sandbox).

**Files Modified:** None (no frozen phase files touched).

**Files Removed:** None.

**Breaking Changes:** None.

**Real end-to-end validation attempted (per your explicit Phase 9 instruction) — results honestly reported, not glossed over:**
- **Anthropic API: genuinely reachable.** Sent a real request to `api.anthropic.com` with an intentionally invalid key; got back a real `401 authentication_error` from Anthropic's own server, confirming SDK wiring/endpoint/network path are correct. Full authenticated call still untested (no real key available in this environment).
- **Google Places API: blocked by sandbox network allowlist**, confirmed via a real request attempt (`places.googleapis.com` not in the allowed domains — got the sandbox proxy's own 403, not a Google response).
- **Playwright/Chromium: blocked by sandbox network allowlist** (browser binary download fails) — confirmed again this phase, consistent with Phase 4/8B. CI's new `playwright-smoke-test` job is specifically designed to close this validation gap in an environment (GitHub Actions) that has real network access.
- **Dependency vulnerabilities: genuinely scanned** via `pip-audit` — found 4 real CVEs, all in dev/tooling dependencies (`pytest`, `black`), none in production runtime dependencies.

**Configuration correction found and fixed during this phase's own verification:** consolidating tool config into `pyproject.toml` initially (in an intermediate draft) added stricter ruff lint categories than were ever actually used to verify Phases 1-8, which retroactively flagged pre-existing patterns in frozen files. Caught before finalizing — `pyproject.toml`'s ruff/mypy config was corrected to precisely match the historical verification scope (documented pre-existing exceptions in `config/logging_config.py` and `tests/test_settings.py`, both already noted in the Phase 2 completion review; `tests/` excluded from the mypy `--strict` gate, matching every phase's actual command). This is documented here rather than silently "fixed" — the point of catching it was itself a real finding.

**New Features:** None (Phase 9 is testing/tooling/CI infrastructure, not application features, per your explicit scope).

**Bug Fixes:** None to application code.

**Refactors:** None to application code — `pyproject.toml` replaces CLI-flag-based tool invocation with declarative config; behaviorally equivalent, verified to produce identical pass/fail results.

**Security Improvements:** Real dependency vulnerability scanning now exists (`pip-audit`, both locally documented in `PRODUCTION_READINESS.md` and wired into CI).

**Performance Improvements:** None.

**Testing Changes:** No new test *files* this phase (application code unchanged) — CI now runs the full existing 204-test suite automatically on every push/PR, plus a real Playwright browser smoke test that this dev sandbox could never run.

**Documentation Changes:**
- `PRODUCTION_READINESS.md` (new, 15 sections, comprehensive).
- Full doc cascade regenerated (this entry + PROJECT_STATE/ROADMAP/HANDOVER/FILE_INVENTORY/RELEASE_NOTES/DEPENDENCY_GRAPH/PROJECT_STATISTICS). `API_SURFACE.md` unchanged this phase (no public signature changes).

---

## Phase 8C — UI Polish & Final Integration Testing

**Date:** 2026-08-04

**Files Created:**
- `API_SURFACE.md` (generated before this phase began, per your request — now a permanent doc, updated within this phase for the new/changed signatures)

**Files Modified:**
- `app.py` — UI polish only, no new business logic, no frozen-architecture changes:
  - `process_leads_batch` internals switched from `executor.map()` to `executor.submit()`+`as_completed()` for incremental progress reporting (same `ThreadPoolExecutor`/`max_workers` sizing per ADR-0002 — concurrency strategy itself unchanged).
  - `process_website`, `process_leads_batch`, `generate_outreach_drafts` gained optional `error_log`/`on_progress` parameters (backward-compatible, default `None`).
  - `render_run_controls` rewritten: real progress bar, explicit "Resume Previous Run" vs. "Start Fresh (discard checkpoint)" buttons, collected error summary.
  - `render_status_log_placeholder` renamed to `render_status_log` and made functional (shows real run errors).
  - New `format_cost_breakdown()` presentation helper (refined cost estimate display; `estimate_run_cost`'s underlying logic unchanged).
- `tests/test_app.py` — added 10 new tests (cost breakdown, error-log collection x4, progress-callback x2, one comprehensive end-to-end integration test).

**Files Removed:** None (a leftover duplicate block of stub tests, never part of any committed/verified version, was found and cleaned from `tests/test_app.py` during this phase — not a removal of prior work, a cleanup of pre-existing dead content).

**Breaking Changes:** None — every signature change is an additive, optional-parameter extension.

**New Features:**
- Live, incrementally-updating progress bar during the audit/screenshot stage (was a static spinner in 8B).
- Explicit resume-vs-fresh-start choice when a matching checkpoint exists, instead of implicit always-resume.
- Per-run error summary surfaced in the UI's status log (was a static placeholder in 8A/8B).
- Refined cost estimate shows a per-stage breakdown (Places search vs. AI drafts), not just one total.

**Explicitly NOT done this milestone (by design, per your Phase 8C scope):**
- No new business logic, no new modules, no changes to any frozen (Phase 1-7, 8A/8B) file's architecture.

**Bug Fixes:**
- Caught and fixed a real bug in two of the new tests during this phase's own development: `list.append` was passed as a 2-argument `on_progress` callback (a 1-argument method), which would have raised `TypeError` at runtime — fixed before merging, not shipped.

**Refactors:** `process_leads_batch`'s internal executor usage pattern only (map -> submit/as_completed) — an implementation detail, not an architectural change; the public contract (bounded `ThreadPoolExecutor`, same sizing) is identical.

**Security Improvements:** None new this phase.

**Performance Improvements:** None new this phase (same bounded concurrency as 8B).

**Testing Changes:**
- 10 new tests added (194 → 204 total), including one comprehensive end-to-end integration test chaining every stage's real function together (search -> process -> AI drafts -> real Excel export/re-read), with only external I/O boundaries mocked.

**Documentation Changes:**
- `API_SURFACE.md` updated for every changed/new `app.py` signature.
- Full doc cascade regenerated (this entry + PROJECT_STATE/ROADMAP/HANDOVER/FILE_INVENTORY/RELEASE_NOTES/DEPENDENCY_GRAPH/PROJECT_STATISTICS).

---

## Phase 8B — Full Orchestration Integration

**Date:** 2026-08-03

**Files Created:**
- `INTEGRATION_REPORT.md`

**Files Modified:**
- `app.py` — integrated all 8 modules in the exact order specified: PlacesClient, SafeFetcher, ContactExtractor, WebsiteAuditor, ScreenshotEngine (+ ThreadPoolExecutor per ADR-0002), CheckpointManager, AI Provider, ExcelExporter.
- `tests/test_app.py` — added 12 new orchestration tests (all dependencies mocked).

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- End-to-end pipeline now runs from the dashboard: search -> fetch/audit/screenshot (bounded parallel) -> checkpoint save -> AI draft generation -> Excel export with a real download button.
- Resume detection: if a checkpoint matching the current search exists, the dashboard offers to resume rather than starting over (PRD Section 9.4).
- Results table filters (rating, has-website, audit score) are now live and drive what gets exported.

**Architecture confirmed (not just claimed):**
- `app.py` is now the only file importing concrete implementations from all 9 other packages — verified via AST scan.
- `ThreadPoolExecutor(max_workers=settings.max_concurrent_requests)` implements ADR-0002's resolution exactly: audit + screenshot are one bounded-parallel stage; AI generation is deliberately sequential (cost-sensitive, not in ADR-0002's scope).
- Zero circular dependencies, confirmed via automated DFS scan after this integration (same as every prior phase).

**Bug Fixes:** None (new code).

**Refactors:** None outside `app.py` itself — no frozen (Phase 1-7) files modified; every module was used strictly through its existing public interface.

**Security Improvements:** None new this phase — inherits SSRF protections from `scraper/fetcher.py` and `screenshot/capture.py` unchanged.

**Performance Improvements:**
- Audit + screenshot stage now runs in parallel (bounded), not sequentially, for the first time in the pipeline's actual execution (previously each module was only tested in isolation).

**Testing Changes:**
- 12 new tests added (182 → 194 total). New tests cover `search_businesses`, `process_website` (5 scenarios), `process_leads_batch` (incl. verifying `ThreadPoolExecutor` sizing), and `generate_outreach_drafts` (3 scenarios) — all with mocked dependencies, no real network/browser/AI calls.

**Documentation Changes:**
- `INTEGRATION_REPORT.md` created — per-module integration status, interfaces used, dependencies, tests executed, assumptions, and temporary limitations.
- Full doc cascade regenerated (this entry + PROJECT_STATE/ROADMAP/HANDOVER/FILE_INVENTORY/RELEASE_NOTES/DEPENDENCY_GRAPH/PROJECT_STATISTICS).

---

## Phase 8A — Streamlit Skeleton, Layout, Forms, Validation Only

**Date:** 2026-08-03

**Files Created:**
- `app.py` (repo root — the only file permitted to import Streamlit)
- `tests/test_app.py`

**Files Modified:** None (no frozen phase files touched).

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- Full page skeleton: title, sidebar search form (keyword, location, radius slider, max-results, audit/outreach toggles), estimated-cost preview, disabled placeholders for the run button, progress bar, results table, filters, export button, and a status log panel — matching the PRD Section 7 dashboard spec.
- `validate_and_build_run_config()` — input validation enforced in code (not just UI widget bounds), per PRD Section 7.1.
- `estimate_run_cost()` — placeholder cost estimate shown before any run, per PRD Section 7.1 (refining the per-unit cost constants against real pricing is explicitly Phase 8C scope).

**Explicitly NOT done this milestone (by design, per your Phase 8A scope):**
- No orchestration — the "Run Search" and "Export to Excel" buttons are rendered but disabled. No calls to `api`, `scraper`, `audit`, `screenshot`, `ai`, `export`, or `checkpoint` happen yet.

**Bug Fixes:** None (new code).

**Refactors:** None — no frozen files touched.

**Security Improvements:** None this milestone.

**Performance Improvements:** None this milestone.

**Testing Changes:**
- 20 new tests added (162 → 182 total). Only the pure, Streamlit-independent functions (`validate_and_build_run_config`, `estimate_run_cost`) are unit tested — UI-rendering functions are thin wrappers around Streamlit widgets, deferred to Phase 8C's "final integration testing."

**Documentation Changes:**
- Full doc cascade regenerated. No new ADR — no novel architectural tradeoff this milestone (the "app.py is the only Streamlit importer" rule was already established in Phase 1's core design decisions).

---

## Phase 7 Approval — Pre-Phase-8 Integrity Pass

**Date:** 2026-08-02

**Files Created:**
- `DEPENDENCY_GRAPH.md` — AST-generated import graph, automated circular-dependency detection (none found).
- `PROJECT_STATISTICS.md` — measured (not estimated) file counts, LOC, test counts, and 96% code coverage.
- `FINAL_ARCHITECTURE.md` — full architecture explainer for onboarding without reading source.

**Files Modified:**
- `PROJECT_STATE.md`, `ROADMAP.md` — Phase 7 marked frozen, Phase 8 marked in progress.
- `FILE_INVENTORY.md` — Phase 7 files marked Frozen; added rows for `DEPENDENCY_GRAPH.md`, `PROJECT_STATISTICS.md`, `FINAL_ARCHITECTURE.md`; corrected total count to a verified 66 (was previously off by a small margin from an estimation error, now direct-counted).
- `RELEASE_NOTES.md` — Phase 7 entry marked Approved.

**Integrity check results:** No stray files, no frozen-file modifications detected (verified via mtimes), all 7 export ZIPs pass CRC integrity check and contain MANIFEST.md/FILE_INVENTORY.md/RELEASE_NOTES.md.

**New capability this pass:** Circular-dependency detection is now automated (DFS over an AST-parsed import graph) rather than manually reasoned about per phase.

---

## Phase 7 — Checkpoint/Resume Mechanism

**Date:** 2026-08-02

**Files Created:**
- `checkpoint/__init__.py`, `checkpoint/manager.py`
- `tests/test_checkpoint.py`

**Files Modified:** None (no frozen phase files touched).

**Files Removed:** None.

**Breaking Changes:** None.

**PRD discrepancy flagged (per standing process):** PRD Section 4's folder structure does not list a `checkpoint/` package. Created one anyway, following the established one-package-per-concern pattern (matches `audit/`, `screenshot/`, `export/`, `ai/`), since PRD Section 9.4 fully specifies the required behavior and Section 10 Phase 7 assigns it as a standalone deliverable. See `checkpoint/manager.py`'s module docstring for full reasoning.

**New Features:**
- `CheckpointManager.save()`/`.load()`/`.exists()`/`.delete()` — persists/restores `Lead` state per run to `data/checkpoints/{run_id}.json` (PRD Section 9.4).
- `generate_run_id()` — deterministic run identifier from search parameters, so re-submitting an identical search can offer to resume.
- `get_incomplete_leads()` — filters a loaded checkpoint down to leads still needing a requested stage.

**Bug Fixes:** None (new code).

**Refactors:** None — no frozen files touched.

**Security Improvements:** None this phase (local JSON file I/O only, no untrusted input beyond what's already validated upstream).

**Performance Improvements:** None this phase.

**Testing Changes:**
- 23 new tests added (139 → 162 total). Pure local file I/O against `tmp_path` — no mocking needed.

**Documentation Changes:**
- Full doc cascade (CHANGELOG/PROJECT_STATE/ROADMAP/HANDOVER/FILE_INVENTORY/RELEASE_NOTES) regenerated.
- No new ADR — the folder-structure discrepancy is documented inline in the module docstring and this changelog entry rather than a dedicated ADR, since it's a straightforward "follow the existing established pattern" decision, not a novel tradeoff with alternatives to weigh.
- `CheckpointError` deliberately NOT added to `domain/exceptions.py` (frozen) — defined locally in `checkpoint/manager.py` instead, still inheriting `LeadFlowError`. Flagged as an Optional Improvement (migrate into `domain/exceptions.py`) pending approval.

---

## Phase 6 — AI Integration

**Date:** 2026-08-02

**Files Created:**
- `ai/base.py`
- `ai/prompts.py`
- `ai/outreach_generator.py`
- `tests/test_ai.py`

**Files Modified:** None (no frozen phase files touched).

**Files Removed:**
- Stale duplicate `exports/` directory (repo-root leftover from an earlier session, containing outdated phase-01 through phase-04 zips missing Phase 5 and, in the case of phase-01, missing the retroactively-added ADR files) — found and removed during the repository integrity check performed before this phase.
- Stray `data/logs/leadflow.log` runtime artifact — gitignored correctly but shouldn't have lingered on disk; removed during the same integrity check.

**Breaking Changes:** None.

**New Features:**
- `ClaudeOutreachProvider.generate_outreach()` — Anthropic Claude API outreach draft generation (PRD Section 2, requirement #8; ADR-0003).
- `ai/prompts.py` — prompt templates with explicit untrusted-data tagging for business name/website (PRD Section 16.4) and a deterministically-appended compliance footer (PRD Section 16.5, never left to the model).
- `BaseAIProvider` ABC (PRD Section 9.6).
- `config/retry.py::build_retryer()` now has its 4th consumer (`api/places_client.py`, `scraper/fetcher.py`, `screenshot/capture.py`, `ai/outreach_generator.py`), reinforcing the Phase 4 extraction decision (ADR-0006).

**Bug Fixes:** None (new code).

**Refactors:** None — no frozen files touched.

**Security Improvements:**
- Prompt-injection mitigation: business name/website (third-party-editable Google Places data) explicitly wrapped in `<business_data>` tags with an instruction that it is data, not commands. Audit findings (fully computed booleans, not raw scraped text) are passed separately and are not subject to the same injection surface by construction.
- Compliance footer appended in code after the API response is parsed, guaranteeing 100% inclusion regardless of model output — not trusted to the model's instruction-following.

**Performance Improvements:** None this phase.

**Testing Changes:**
- 11 new tests added (128 → 139 total). Anthropic SDK fully mocked — no real API calls in any test. SDK method signature (`messages.create`) and exception types verified against the installed package via introspection before writing code, not assumed from training data.

**Documentation Changes:**
- CHANGELOG/PROJECT_STATE/ROADMAP/HANDOVER regenerated.
- No new ADR required — the AI provider decision was already recorded in ADR-0003; this phase implements it without introducing a new open architectural question.
- Repository integrity check performed before this phase (see "Files Removed" above) at the user's explicit request.

---

## Phase 5 — Export Engine

**Date:** 2026-08-02

**Files Created:**
- `export/base.py`
- `export/excel_exporter.py`
- `tests/test_exporter.py`

**Files Modified:** None (no frozen phase files touched).

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- `ExcelExporter.export()` — single-sheet formatted `.xlsx` export (PRD Section 2, requirement #7): all `Lead` fields, hyperlinked Website and Screenshot columns, Yes/No-rendered audit booleans, truncated draft preview, auto-sized columns.
- `BaseExporter` ABC (PRD Section 9.6).

**Bug Fixes:** None (new code).

**Refactors:** None — no frozen files touched.

**Security Improvements:** None this phase (pure local file I/O, no network/untrusted input beyond what's already validated upstream).

**Performance Improvements:** None this phase.

**Testing Changes:**
- 16 new tests added (112 → 128 total). Uses real `openpyxl` workbook read/write against `tmp_path` — no mocking needed since this is local file I/O, not network or browser automation.

**Documentation Changes:**
- This CHANGELOG.md, `PROJECT_STATE.md`, `ROADMAP.md`, `HANDOVER.md` regenerated this phase per the standing process.
- No new ADR required — no novel architectural decision this phase (straightforward `BaseExporter` implementation, no open questions).

---

## Phase 4 — Screenshot Engine

**Date:** 2026-08-02

**Files Created:**
- `screenshot/base.py`
- `screenshot/capture.py`
- `config/retry.py`
- `tests/test_screenshot.py`
- `docs/adr/0007-playwright-ssrf-mitigation-scope.md`
- `PROJECT_STATE.md`, `ROADMAP.md`, `HANDOVER.md` (new process artifacts, first generated this phase)

**Files Modified:**
- `docs/adr/0006-retry-backoff-pattern.md` — updated to record that the predicted third occurrence of the retry pattern happened this phase, triggering the extraction described below.
- `docs/adr/README.md` — added ADR-0007 index entry.

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- `PlaywrightScreenshotEngine.capture()` — full-page PNG screenshot capture via Playwright's sync API (PRD Section 2, requirement #5; Section 9.6).
- `config/retry.py::build_retryer()` — shared retry-policy builder, extracted per ADR-0006's stated trigger (third independent occurrence of the pattern).

**Bug Fixes:** None (new code).

**Refactors:**
- None applied to frozen Phase 1-3 files. `api/places_client.py` and `scraper/fetcher.py` still contain their own local retry-builder copies — migrating them to `config/retry.py` is logged as an **Optional Improvement pending explicit approval**, not applied automatically (phase-discipline rule).

**Security Improvements:**
- SSRF pre-check (scheme + DNS/IP-range validation) added to screenshot capture, closing an otherwise-silent gap where Playwright's browser network stack bypassed `scraper/fetcher.py`'s protections entirely. Known residual limitation (no redirect-chain re-validation inside the browser) explicitly documented in ADR-0007, not hidden.

**Performance Improvements:** None this phase (ThreadPoolExecutor batching of screenshot calls is Phase 8 orchestration scope, per ADR-0002).

**Testing Changes:**
- 16 new tests added (96 → 112 total). Playwright fully mocked throughout — no real browser launched in any test.

**Documentation Changes:**
- Added `docs/adr/0007-playwright-ssrf-mitigation-scope.md`.
- Updated `docs/adr/0006-retry-backoff-pattern.md` and `docs/adr/README.md`.
- First generation of `PROJECT_STATE.md`, `ROADMAP.md`, `HANDOVER.md` per the new standing process established this phase.
- **Post-completion:** PRD-vs-roadmap discrepancy found (PRD Section 10's Phase 4 line item mentioned `ThreadPoolExecutor` inside the screenshot engine itself, conflicting with the Section 9.6 single-URL interface and ADR-0002). Flagged to user; **user approved keeping the original architecture** — `capture()` stays single-URL, `ThreadPoolExecutor` deferred to Phase 8. Resolution recorded in `docs/adr/0002-concurrency-strategy.md`.

**Phase 4 status: ✅ Approved by user.**

---

## Phase 3 — Safe Fetching & Website Audit

**Date:** 2026-08-02

**Files Created:**
- `scraper/fetcher.py`
- `scraper/contact_extractor.py`
- `audit/base.py`
- `audit/website_audit.py`
- `tests/test_fetcher_ssrf.py`
- `tests/test_contact_extractor.py`
- `tests/test_audit.py`
- `docs/adr/0005-ssrf-protection-design.md`

**Files Modified:** None (Phase 1 and Phase 2 files untouched).

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- `SafeFetcher.fetch()` — SSRF-guarded website fetching (PRD Section 16.1, 16.2): scheme allowlist, DNS-resolved IP-range blocking, redirect re-validation (max 3 hops), timeout, and streamed max-response-size enforcement.
- `extract_emails()` / `extract_phone_numbers()` / `extract_contacts()` — PII extraction from already-fetched HTML text (PRD Section 2, requirement #6).
- `WebsiteAuditor.audit()` — full 7-check weighted scoring implementation of PRD Section 9.2.

**Bug Fixes:** None (new code).

**Refactors:** None — Phase 1/2 files untouched per phase-discipline rule.

**Security Improvements:**
- Full SSRF protection suite implemented and unit-tested per PRD Section 16.1 (see ADR-0005).
- Resource-exhaustion protection (timeout + streamed size cap) per PRD Section 16.2.

**Performance Improvements:** None this phase (concurrency for this stage is Phase 4/8 scope).

**Testing Changes:**
- 46 new tests added (50 → 96 total). Includes a dedicated static-analysis test (`test_audit_module_performs_no_network_io`, `test_contact_extractor_module_performs_no_network_io`) that fails automatically if either module ever imports a network library — enforces "no audit code may bypass fetcher.py" structurally, not just by convention.

**Documentation Changes:**
- Added `docs/adr/0005-ssrf-protection-design.md`.
- This CHANGELOG.md and `docs/adr/` created retroactively this phase, backfilling Phases 1-2 (per new phase-discipline process).

---

## Phase 2 — Google Places Integration

**Date:** 2026-08-02 (retroactively logged)

**Files Created:**
- `api/places_models.py`
- `api/places_client.py`
- `tests/test_places_client.py`
- `tests/test_places_models.py`
- `docs/adr/0004-google-places-api-new.md`
- `docs/adr/0006-retry-backoff-pattern.md`

**Files Modified:**
- `requirements.txt` (added `types-requests`)

**Files Removed:** None.

**Breaking Changes:** None.

**New Features:**
- `PlacesClient.search_businesses()` — Text Search (New) with pagination via `pageToken`/`nextPageToken` (PRD Section 2, requirement #1; Section 9.6).
- `PlacesClient.get_place_details()` — Place Details (New) single-place lookup.
- Retry/backoff via `tenacity`, sourced entirely from `Settings` (PRD Section 3).

**Bug Fixes:** None (new code).

**Refactors:** None.

**Security Improvements:**
- Non-retryable client errors (4xx) fail fast instead of burning API quota on retries.

**Performance Improvements:**
- Rate limiting (`_throttle()`) to respect `places_rate_limit_per_sec`.

**Testing Changes:**
- 20 new tests added (20 → 50 total after the follow-up throttle/timeout/connection-error tests requested post-review).

**Documentation Changes:**
- Added `docs/adr/0004-google-places-api-new.md`, `docs/adr/0006-retry-backoff-pattern.md` (retroactive).

---

## Phase 1 — Project Setup & Domain Layer

**Date:** 2026-08-02 (retroactively logged)

**Files Created:**
- `domain/models.py`, `domain/exceptions.py`
- `config/settings.py`, `config/logging_config.py`
- `.env.example`, `.gitignore`, `requirements.txt`
- `tests/test_models.py`, `tests/test_exceptions.py`, `tests/test_settings.py`, `tests/test_logging_config.py`
- Package scaffolding: `api/`, `scraper/`, `audit/`, `screenshot/`, `ai/`, `export/`, `tests/` `__init__.py` files; `data/{raw,checkpoints,exports}/.gitkeep`
- `docs/adr/0001-domain-layer-separation.md`
- `docs/adr/0002-concurrency-strategy.md`
- `docs/adr/0003-ai-provider-selection.md`

**Files Modified:**
- `config/settings.py` — added `USER_AGENT`, `RETRY_ATTEMPTS`, `RETRY_MULTIPLIER`, `RETRY_MAX_WAIT` fields (post-review improvement, same phase).
- `.env.example` — documented the same new fields.

**Files Removed:** None.

**Breaking Changes:** None (first phase).

**New Features:**
- Domain model layer (`Business`, `AuditResult`, `OutreachDraft`, `Lead`, `RunConfig`) per PRD Section 9.3.
- `LeadFlowError` exception hierarchy per PRD Section 9.5.
- Validated `Settings` (pydantic) and structured logging setup per PRD Section 3, 5.2.

**Bug Fixes:** None (first phase).

**Refactors:** None (first phase).

**Security Improvements:**
- `get_settings()` wraps `pydantic.ValidationError` explicitly into `ConfigError` (post-review fix — previously caught bare `Exception`).

**Performance Improvements:** None this phase.

**Testing Changes:**
- 20 tests established as the initial baseline (17 → 20 after the settings follow-up).

**Documentation Changes:**
- `docs/adr/0001` through `0003` created retroactively this phase (Phase 3), backfilling decisions actually made during Phase 1.
