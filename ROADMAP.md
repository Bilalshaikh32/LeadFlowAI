# LeadFlow AI — Roadmap

Source of truth for phase scope: `LeadFlowAI_PRD.md` Section 10. This file
tracks live status; the PRD itself is not edited per-phase.

- ✅ = Complete and frozen (approved)
- 🟡 = Complete, awaiting user approval
- ⬜ = Not started

---

### ✅ Phase 1 — Project Setup & Domain Layer
Repo scaffold, `.env.example`, `requirements.txt`, `config/logging_config.py`,
`config/settings.py`, `domain/models.py`, `domain/exceptions.py`.
**Files:** 4 production + 4 test files. **Tests:** 20. **Approved.**

### ✅ Phase 2 — Google Places Integration
`api/places_models.py`, `api/places_client.py` (Places API New, rate
limiting, retry), unit tests with mocked responses.
**Files:** 2 production + 2 test files. **Tests:** +30 (50 total). **Approved.**

### ✅ Phase 3 — Safe Fetching & Website Audit
`scraper/fetcher.py` (SSRF guard, size/timeout limits),
`scraper/contact_extractor.py`, `audit/base.py`, `audit/website_audit.py`
(scoring per PRD 9.2), unit tests including SSRF test cases.
**Files:** 4 production + 3 test files. **Tests:** +46 (96 total). **Approved.**

### ✅ Phase 4 — Screenshot Engine
`screenshot/base.py`, `screenshot/capture.py` (Playwright sync API),
bounded concurrency via `ThreadPoolExecutor` (deferred to Phase 8
orchestration per ADR-0002 — see ADR-0002 update for the resolved
PRD-vs-roadmap discrepancy), tests with mocked Playwright.
**Files:** 3 production (incl. `config/retry.py`) + 1 test file.
**Tests:** +16 (112 total). **Approved.**

### ✅ Phase 5 — Export Engine
`export/base.py`, `export/excel_exporter.py` with formatting, hyperlinks
to screenshots, column auto-sizing, tests.
**Files:** 2 production + 1 test file. **Tests:** +16 (128 total). **Approved.**

### ✅ Phase 6 — AI Integration
`ai/prompts.py` (untrusted-content tagging + compliance footer template),
`ai/base.py`, `ai/outreach_generator.py` (Anthropic Claude API per
ADR-0003), tests with mocked AI calls.
**Files:** 3 production + 1 test file. **Tests:** +11 (139 total). **Approved.**

### ✅ Phase 7 — Checkpoint/Resume Mechanism
Checkpoint read/write logic (PRD Section 9.4), integrated into the
orchestration flow, tests.
**Files:** 2 production (new `checkpoint/` package — see CHANGELOG for PRD folder-structure discrepancy note) + 1 test file. **Tests:** +23 (162 total). **Approved.**

### ✅ Phase 8 — Streamlit UI (COMPLETE, FROZEN — approved)
`app.py` orchestration wiring all modules (via ABC interfaces) together —
this is where `ThreadPoolExecutor` batching (ADR-0002) actually gets
applied to the audit/screenshot stage — progress bar, cost estimate,
filters, resume option, export button.

**8A — Skeleton, layout, forms, validation:** ✅ Complete, frozen (approved).
`app.py` created (skeleton + forms + validation only, no orchestration), `tests/test_app.py`.
**Files:** 1 production + 1 test file. **Tests:** +20 (182 total).

**8B — Integration + orchestration:** ✅ Complete, frozen (approved).
All 8 modules integrated in order (PlacesClient, SafeFetcher,
ContactExtractor, WebsiteAuditor, ScreenshotEngine + ThreadPoolExecutor
per ADR-0002, CheckpointManager, AI Provider, ExcelExporter).
**Files:** `app.py` modified, `tests/test_app.py` extended, `INTEGRATION_REPORT.md` new.
**Tests:** +12 (194 total).

**8C — Polish + final integration testing:** ✅ Complete, frozen (approved).
Real progress bar, explicit resume/start-fresh controls, error
reporting, refined cost breakdown, end-to-end integration test. No new
business logic or architecture changes.
**Files:** `app.py` modified, `tests/test_app.py` extended, `API_SURFACE.md` new (generated pre-8C, updated within it).
**Tests:** +10 (204 total).

### 🟡 Phase 9 — Testing & CI (IN PROGRESS)
Full unit test suite review, real end-to-end validation attempts,
`mypy`/`ruff`/`black`/`pytest`/`coverage` config consolidated into
`pyproject.toml`, GitHub Actions CI (incl. a real Playwright smoke-test
job for the network access this dev sandbox never had).
**Files:** `pyproject.toml`, `.github/workflows/ci.yml`,
`PRODUCTION_READINESS.md` (new). No application code changed.

### ⬜ Phase 10 — Packaging & Docs
`README.md`, final `pyproject.toml`, final QA pass, packaging.

---

## Running Totals (as of Phase 9)

- **Production files:** 21 (`app.py` fully polished)
- **Test files:** 15
- **Tests passing:** 204 / 204
- **ADRs recorded:** 7
- **Frozen phases:** 1, 2, 3, 4, 5, 6, 7, 8 (all milestones: 8A, 8B, 8C)
