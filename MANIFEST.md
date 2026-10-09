# Phase 9 Export — Manifest

**Phase:** 9 — Testing & CI

## Files in this export
pyproject.toml (new), .github/workflows/ci.yml (new), PRODUCTION_READINESS.md (new),
CHANGELOG.md, PROJECT_STATE.md, ROADMAP.md, HANDOVER.md, FILE_INVENTORY.md,
RELEASE_NOTES.md, DEPENDENCY_GRAPH.md, PROJECT_STATISTICS.md

## Verification status at export time (via pyproject.toml alone, no CLI flags)
pytest: 204/204 passing | mypy (production code): clean (29 files) | ruff: clean | black --check: clean
Circular dependencies: NONE (re-confirmed)
pip-audit: 4 CVEs found, all in dev-only tooling (pytest, black), zero in production dependencies

## Real end-to-end validation results (honestly reported)
- Anthropic API: GENUINELY REACHABLE (real 401 from api.anthropic.com confirmed)
- Google Places API: BLOCKED by sandbox network allowlist (confirmed via real request attempt)
- Playwright/Chromium: BLOCKED by sandbox network allowlist (confirmed again)
- CI's new playwright-smoke-test job is designed to close this gap on GitHub's real-network runners

## No frozen files modified
No Phase 1-8 file was touched. No application code changed this phase --
pure testing/tooling/CI infrastructure, per your explicit Phase 9 scope.
