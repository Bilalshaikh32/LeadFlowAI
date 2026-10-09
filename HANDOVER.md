# LeadFlow AI — Handover Document

If you are picking this project up fresh (new chat, new person, or after
a context loss), read this file first, then `PROJECT_STATE.md`, then
`ROADMAP.md`, in that order. This file explains the *process*; those
files explain the *current state*.

## What This Project Is

A production-quality Python tool that searches businesses via Google
Places API (New), audits their websites, screenshots them, drafts AI
outreach via Anthropic Claude, and exports everything to Excel through a
Streamlit dashboard. Owner: Bilal.

## Source-of-Truth Documents (read in this order)

1. **`LeadFlowAI_PRD.md`** (v2.0) — the full requirements spec. This is
   the ultimate source of truth for scope, architecture, and acceptance
   criteria. Every implemented feature must trace back to a PRD section.
2. **`LeadFlowAI_ClaudeCode_Prompt.md`** — the execution contract: hard
   rules, build order, and the Mandatory Phase Completion Review format.
   If you are an AI continuing this work, this file's rules govern *how*
   you work, not just what to build.
3. **`ROADMAP.md`** — live status of all 10 phases.
4. **`PROJECT_STATE.md`** — snapshot of the current file tree, quality
   gate status, frozen files, and pending decisions.
5. **`CHANGELOG.md`** — full history, phase by phase.
6. **`docs/adr/`** — every non-trivial architecture decision, with
   reasoning, alternatives considered, and known tradeoffs. Read these
   before proposing a different approach to something already decided —
   the reasoning is probably already recorded.
7. **`PRODUCTION_READINESS.md`** (Phase 9) — an honest 15-section audit
   (security, SSRF, prompt injection, dependencies, performance,
   scalability, testing gaps, mocked-vs-real validation, risk matrix).
   Read before assuming any part of this project is production-ready
   without checking what's actually been validated against the real
   world vs. only mocks.

## The Process Rules (do not skip these)

1. **Phase discipline.** Never start a phase automatically. Never merge
   phases. Never skip phases. Before starting any new phase: verify the
   previous phase is fully complete, compare against the PRD and roadmap,
   verify tests/docs/architecture, then produce a Phase Completion Report
   and wait for explicit user approval.
2. **Frozen files.** Once a phase is approved, its files are frozen. Do
   not modify them in a later phase without an explicit, separate user
   request — even to fix a lint nitpick or apply a nicer pattern found
   later. See `PROJECT_STATE.md`'s "Frozen Files" list.
3. **PRD synchronization.** Every implemented feature must cite its PRD
   section + requirement. Anything not explicitly in the PRD is flagged
   as "Optional Improvement," not silently implemented.
4. **No silent scope expansion.** If you notice a gap (like the
   Playwright/SSRF gap found in Phase 4 — see ADR-0007), document it,
   flag it, and propose a scoped fix — don't unilaterally build a bigger
   solution than the current phase calls for.
5. **After every phase**, automatically produce (do not wait to be asked):
   - Updated `CHANGELOG.md`
   - Updated `PROJECT_STATE.md`
   - Updated `ROADMAP.md`
   - Updated `HANDOVER.md` (this file, if anything process-relevant changed)
   - Updated/new ADRs for any decision made that phase
   - A full Phase Export (every new/modified file, shown in full, not summarized)
   - A Resume Marker
   - A Restart Prompt (see below)

## Architecture Quick Reference

- **Dependency direction:** `domain/` depends on nothing. Every other
  module depends on `domain/` (and `config/`) only — never on each other
  directly. Only `app.py` (Phase 8, not yet built) is allowed to import
  concrete implementations from every module and wire them together via
  the ABC interfaces (`BaseAuditor`, `BaseScreenshotEngine`,
  `BaseAIProvider`, `BaseExporter`).
- **Concurrency:** synchronous pipeline by default; `ThreadPoolExecutor`
  only for the audit/screenshot batch stage, applied at the `app.py`
  orchestration layer (Phase 8), not inside individual module methods.
  See ADR-0002.
- **SSRF:** `scraper/fetcher.py` is the sole choke point for `requests`-
  based fetches. `screenshot/capture.py` has its own narrower,
  independently-duplicated pre-check for Playwright navigation (ADR-0007)
  — these are two different HTTP stacks with two different (documented)
  protection levels.
- **Retry:** `config/retry.py::build_retryer()` is the current shared
  helper (added Phase 4). `api/places_client.py` and `scraper/fetcher.py`
  still have their own older local copies (frozen, not migrated — see
  ADR-0006).

## How to Verify the Codebase Is in the State This Document Claims

```bash
cd LeadFlowAI
pip install -e ".[dev]"          # pyproject.toml, Phase 9 -- no more CLI flags needed
python -m pytest                  # config comes from pyproject.toml
python -m mypy app.py domain/ config/ api/ scraper/ audit/ screenshot/ export/ ai/ checkpoint/
python -m ruff check .
python -m black --check .
python -m pip_audit -r requirements.txt   # dependency vulnerability scan
```
Expected as of Phase 9: 204 tests passing, mypy clean (production code;
`tests/` deliberately excluded from the `--strict` gate per
`pyproject.toml`'s documented comment), ruff clean, black clean.
`pip-audit` will report 4 known CVEs in dev-only tooling (`pytest`,
`black`) — see `PRODUCTION_READINESS.md` Section 5, not a blocker.

## What's NOT Built Yet

`README.md` and final packaging (Phase 10). Everything else — `app.py`,
`export/`, `ai/`, `checkpoint/`, `pyproject.toml`, CI — is now complete.
See `ROADMAP.md` for the exact remaining phase order — do not build these
out of order.
