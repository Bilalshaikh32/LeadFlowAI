# LeadFlow AI — File Inventory

**Generated:** Phase 9 completion (2026-08-06)
**Scope:** Every tracked project file. Runtime artifacts (`data/logs/*.log`,
`__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`) are
gitignored and intentionally excluded.

| Relative Path | Introduced (Phase) | Created / Modified | Status |
|---|---|---|---|
| `.env.example` | 1 | Created (Modified: Phase 1 post-review) | Frozen |
| `app.py` | 8A | Created; Modified (8B, 8C) | Frozen (Phase 8 fully approved) |
| `.gitignore` | 1 | Created | Frozen |
| `CHANGELOG.md` | 3 (first created) | Modified every phase since | Active |
| `PROJECT_STATE.md` | 4 (first created) | Modified every phase since | Active |
| `ROADMAP.md` | 4 (first created) | Modified every phase since | Active |
| `HANDOVER.md` | 4 (first created) | Modified every phase since | Active |
| `FILE_INVENTORY.md` | 6 (first created) | Modified every phase since | Active |
| `RELEASE_NOTES.md` | 6 (first created) | Modified every phase since | Active |
| `INTEGRATION_REPORT.md` | 8B (first created) | Created | Active |
| `API_SURFACE.md` | 8C (generated pre-8C per request) | Created; Modified (8C -- signature updates) | Active |
| `PRODUCTION_READINESS.md` | 9 (first created) | Created | Active |
| `pyproject.toml` | 9 | Created | Active |
| `.github/workflows/ci.yml` | 9 | Created | Active |
| `DEPENDENCY_GRAPH.md` | 7 (post-approval integrity pass) | Created | Active |
| `PROJECT_STATISTICS.md` | 7 (post-approval integrity pass) | Created | Active |
| `FINAL_ARCHITECTURE.md` | 7 (post-approval integrity pass) | Created | Active |
| `requirements.txt` | 1 | Created (Modified: Phase 1 post-review, Phase 2) | Frozen |
| `ai/__init__.py` | 1 | Created | Frozen |
| `ai/base.py` | 6 | Created | Frozen |
| `ai/outreach_generator.py` | 6 | Created | Frozen |
| `ai/prompts.py` | 6 | Created | Frozen |
| `api/__init__.py` | 1 | Created | Frozen |
| `api/places_client.py` | 2 | Created | Frozen |
| `api/places_models.py` | 2 | Created | Frozen |
| `audit/__init__.py` | 1 | Created | Frozen |
| `audit/base.py` | 3 | Created | Frozen |
| `audit/website_audit.py` | 3 | Created | Frozen |
| `checkpoint/__init__.py` | 7 | Created | Frozen |
| `checkpoint/manager.py` | 7 | Created | Frozen |
| `config/__init__.py` | 1 | Created | Frozen |
| `config/logging_config.py` | 1 | Created | Frozen |
| `config/retry.py` | 4 | Created | Frozen |
| `config/settings.py` | 1 | Created (Modified: Phase 1 post-review) | Frozen |
| `data/checkpoints/.gitkeep` | 1 | Created | Frozen |
| `data/exports/.gitkeep` | 1 | Created | Frozen |
| `data/raw/.gitkeep` | 1 | Created | Frozen |
| `docs/adr/0001-domain-layer-separation.md` | 1 (documented in 3) | Created | Active (reference doc) |
| `docs/adr/0002-concurrency-strategy.md` | 1 (documented in 3) | Modified (Phase 4 resolution note) | Active (reference doc) |
| `docs/adr/0003-ai-provider-selection.md` | 1 (documented in 3) | Modified (Phase 6 status update) | Active (reference doc) |
| `docs/adr/0004-google-places-api-new.md` | 2 | Created | Active (reference doc) |
| `docs/adr/0005-ssrf-protection-design.md` | 3 | Created | Active (reference doc) |
| `docs/adr/0006-retry-backoff-pattern.md` | 2 | Modified (Phase 4, Phase 6 updates) | Active (reference doc) |
| `docs/adr/0007-playwright-ssrf-mitigation-scope.md` | 4 | Created | Active (reference doc) |
| `docs/adr/README.md` | 3 | Modified every time an ADR is added | Active (reference doc) |
| `domain/__init__.py` | 1 | Created | Frozen |
| `domain/exceptions.py` | 1 | Created | Frozen |
| `domain/models.py` | 1 | Created | Frozen |
| `export/__init__.py` | 1 | Created | Frozen |
| `export/base.py` | 5 | Created | Frozen |
| `export/excel_exporter.py` | 5 | Created | Frozen |
| `scraper/__init__.py` | 1 | Created | Frozen |
| `scraper/contact_extractor.py` | 3 | Created | Frozen |
| `scraper/fetcher.py` | 3 | Created | Frozen |
| `screenshot/__init__.py` | 1 | Created | Frozen |
| `screenshot/base.py` | 4 | Created | Frozen |
| `screenshot/capture.py` | 4 | Created | Frozen |
| `tests/__init__.py` | 1 | Created | Frozen |
| `tests/test_ai.py` | 6 | Created | Frozen |
| `tests/test_app.py` | 8A | Created; Modified (8B, 8C) | Frozen (Phase 8 fully approved) |
| `tests/test_checkpoint.py` | 7 | Created | Frozen |
| `tests/test_audit.py` | 3 | Created | Frozen |
| `tests/test_contact_extractor.py` | 3 | Created | Frozen |
| `tests/test_exceptions.py` | 1 | Created | Frozen |
| `tests/test_exporter.py` | 5 | Created | Frozen |
| `tests/test_fetcher_ssrf.py` | 3 | Created | Frozen |
| `tests/test_logging_config.py` | 1 | Created | Frozen |
| `tests/test_models.py` | 1 | Created | Frozen |
| `tests/test_places_client.py` | 2 | Created | Frozen |
| `tests/test_places_models.py` | 2 | Created | Frozen |
| `tests/test_screenshot.py` | 4 | Created | Frozen |
| `tests/test_settings.py` | 1 | Created | Frozen |

**Totals:** 72 tracked files — verified by direct count (20 production
modules incl. `app.py`, 15 test files, 7 ADRs + 1 ADR index, 12 process
docs, 1 CI workflow file, 4 config/meta files (`.env.example`,
`.gitignore`, `requirements.txt`, `pyproject.toml`), 9 `__init__.py`
production-package markers, 3 `.gitkeep` placeholders). A stray
`.coverage` runtime artifact is removed at every integrity pass but is
still not gitignored — flagged since Phase 6, still pending approval.

**Status legend:**
- **Frozen** — approved in a prior phase; may not be modified without explicit user approval.
- **Active (awaiting approval)** — code-complete this phase, not yet frozen.
- **Active (reference doc)** — process/decision documentation, updated as needed across phases (not subject to the code-freeze rule).

**Deprecated/removed this session (not listed above, historical record only):**
- `exports/` directory at repo root (stale duplicate zips from an earlier session) — removed during the pre-Phase-6 integrity check.
- `data/logs/leadflow.log` — runtime artifact, regenerates on every test run, gitignored, never a tracked file.
