# LeadFlow AI — Integration Report (Phase 8B)

Records, per module, exactly how each piece was wired into `app.py`, in
the exact integration order you specified. Each step was verified
individually before moving to the next (see "Tests Executed" per
module — these were run standalone after each step, not just at the end).

**Verification method note:** this sandbox has no live browser/display,
so "verify the application still runs" was operationalized as: (1)
`python -c "import app"` succeeds with no error, (2) `mypy --strict
app.py` passes, (3) the relevant existing module test file(s) still pass
after the integration. This is stated explicitly rather than silently
assumed — a real `streamlit run app.py` smoke test against a browser is
Phase 8C's "final integration testing" scope.

---

## 1. PlacesClient

- **Integration status:** ✅ Complete
- **Interfaces used:** `api.places_client.PlacesClient.search_businesses(config) -> list[Business]` (concrete class, no ABC — `api/` doesn't define one per PRD Section 9.6, which only requires ABCs for `audit`, `screenshot`, `ai`, `export`)
- **Dependencies:** `config.settings.Settings` (constructor-injected)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_places_client.py` (38 passed)
- **Assumptions made:** None — direct, literal use of the Phase 2 interface.
- **Temporary limitations:** None specific to this step.

## 2. SafeFetcher

- **Integration status:** ✅ Complete
- **Interfaces used:** `scraper.fetcher.SafeFetcher.fetch(url) -> FetchResult`
- **Dependencies:** `config.settings.Settings`
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_fetcher_ssrf.py` (48 passed)
- **Assumptions made:** A lead with no `website` is skipped entirely (no fetch attempted) — matches every other module's existing null-website handling pattern.
- **Temporary limitations:** Fetch failures are logged and swallowed per-lead (not surfaced individually in the UI yet) — Phase 8C's "error reporting" milestone will surface these more visibly.

## 3. ContactExtractor

- **Integration status:** ✅ Complete
- **Interfaces used:** `scraper.contact_extractor.extract_contacts(html) -> list[str]`
- **Dependencies:** None beyond the HTML already fetched by step 2 (not fetched a second time)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_contact_extractor.py`, `tests/test_fetcher_ssrf.py` (58 passed)
- **Assumptions made:** None.
- **Temporary limitations:** None specific to this step.

## 4. WebsiteAuditor

- **Integration status:** ✅ Complete
- **Interfaces used:** `audit.base.BaseAuditor` via `audit.website_audit.WebsiteAuditor.audit(url, html) -> AuditResult`
- **Dependencies:** Same fetched HTML as steps 2-3 (single fetch per lead, reused across all three stages)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_audit.py`, `tests/test_contact_extractor.py`, `tests/test_fetcher_ssrf.py` (74 passed)
- **Assumptions made:** None.
- **Temporary limitations:** None specific to this step.

## 5. ScreenshotEngine + ThreadPoolExecutor (ADR-0002)

- **Integration status:** ✅ Complete
- **Interfaces used:** `screenshot.base.BaseScreenshotEngine` via `screenshot.capture.PlaywrightScreenshotEngine.capture(url, output_path) -> Path | None`
- **Dependencies:** `config.settings.Settings` (`max_concurrent_requests`)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_audit.py`, `tests/test_contact_extractor.py`, `tests/test_fetcher_ssrf.py`, `tests/test_screenshot.py` (90 passed)
- **Assumptions made:** Per ADR-0002, audit and screenshot are batched together as ONE bounded-parallel stage (`process_leads_batch`), not two separate thread pools. `ThreadPoolExecutor(max_workers=settings.max_concurrent_requests)` is constructed exactly once per run, matching ADR-0002's resolution.
- **Temporary limitations:** Real browser launches aren't testable in this sandbox (no network access to the Playwright browser CDN) — all verification here is via mocked `PlaywrightScreenshotEngine`, same as Phase 4.

## 6. CheckpointManager

- **Integration status:** ✅ Complete
- **Interfaces used:** `checkpoint.manager.CheckpointManager.exists/.load/.save`, `generate_run_id(config)`, `get_incomplete_leads(leads, config)`
- **Dependencies:** None beyond `RunConfig` and `Lead` (domain types)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_checkpoint.py` (43 passed)
- **Assumptions made:** On a fresh run, a checkpoint is saved immediately after the search stage (business data only), then again after audit+screenshot, then again after AI drafts — so an interruption at any point loses at most one stage's work, not the whole run.
- **Temporary limitations:** Carried over from Phase 7 (documented there, not new): `get_incomplete_leads` doesn't gate on screenshot success — a lead whose screenshot failed but whose requested audit/draft succeeded is still treated as "complete" on resume.

## 7. AI Provider (Anthropic Claude)

- **Integration status:** ✅ Complete
- **Interfaces used:** `ai.base.BaseAIProvider` via `ai.outreach_generator.ClaudeOutreachProvider.generate_outreach(business, audit) -> OutreachDraft`
- **Dependencies:** `config.settings.Settings` (`anthropic_api_key`)
- **Tests executed after this step:** `tests/test_app.py`, `tests/test_ai.py` (31 passed)
- **Assumptions made:** Deliberately kept **sequential**, not thread-pooled — ADR-0002 scopes bounded parallelism explicitly to "the audit + screenshot stage" only, and AI calls are the most cost-sensitive step in the pipeline, so sequential execution was chosen as a conscious extension of that same reasoning, not an oversight.
- **Temporary limitations:** No per-draft cost tracking shown yet during generation (the pre-run estimate from Phase 8A is static) — real-time cost tracking is Phase 8C "cost estimate" polish scope.

## 8. ExcelExporter

- **Integration status:** ✅ Complete
- **Interfaces used:** `export.base.BaseExporter` via `export.excel_exporter.ExcelExporter.export(leads, output_path) -> Path`
- **Dependencies:** None beyond the fully-assembled `Lead` list
- **Tests executed after this step:** Full suite, `tests/` (194 passed)
- **Assumptions made:** Export operates on the currently-**filtered** table (rating/website/audit-score filters applied), not the full unfiltered lead list — so what the user sees is what they download. This wasn't explicitly specified in the PRD one way or the other; flagged here as an interpretation choice, not hidden.
- **Temporary limitations:** The exported file is written to `data/exports/leads.xlsx` (fixed filename, overwritten each export) and then offered via `st.download_button`. Per-run unique filenames / a persistent export history are Phase 8C/9 polish scope, not yet implemented.

---

## Cross-Cutting Notes

- **Dependency direction verified:** `app.py` now imports from all 9 first-party packages (`ai`, `api`, `audit`, `checkpoint`, `config`, `domain`, `export`, `scraper`, `screenshot`) — confirmed via AST scan that it is the ONLY file doing so, and that this doesn't introduce any circular dependency (automated DFS check: **NONE found**).
- **Error handling pattern:** every per-lead operation (fetch, audit, screenshot, AI draft) catches its specific `LeadFlowError` subclass and logs+continues, so one bad website never aborts the whole batch — consistent with the pattern established in every prior phase.
- **No frozen files modified:** every module integrated (Phases 1-7) was used exactly as its existing public interface defines; none needed changes to support this integration.
