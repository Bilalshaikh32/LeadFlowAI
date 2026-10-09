# LeadFlow AI — Project State

**Last updated:** Phase 9 completion (2026-08-06)
**This file is regenerated after every phase.** It is a snapshot, not a
history -- see `CHANGELOG.md` for history and `docs/adr/` for decision
reasoning.

## Status at a Glance

| Phase | Name | Status |
|---|---|---|
| 1 | Project Setup & Domain Layer | Complete, frozen |
| 2 | Google Places Integration | Complete, frozen |
| 3 | Safe Fetching & Website Audit | Complete, frozen |
| 4 | Screenshot Engine | Complete, frozen |
| 5 | Export Engine | Complete, frozen |
| 6 | AI Integration | Complete, frozen |
| 7 | Checkpoint/Resume Mechanism | Complete, frozen |
| 8 | Streamlit UI | Complete, frozen (all milestones approved) |
| 9 | Testing & CI | Complete -- **awaiting approval** |
| 10 | Packaging & Docs | Not started |

## Quality Gate Status (as of Phase 9, via pyproject.toml alone -- no CLI flags)

| Check | Result |
|---|---|
| pytest | **204/204 passing** |
| mypy --strict (app.py, domain/, config/, api/, scraper/, audit/, screenshot/, export/, ai/, checkpoint/) | **Clean -- 29 source files** |
| ruff (Phase 7 files) | **Clean** |
| black --check (Phase 7 files) | **Clean** |

## Full Directory Tree

```
LeadFlowAI/
├── .env.example
├── .gitignore
├── CHANGELOG.md
├── PROJECT_STATE.md          <- this file
├── ROADMAP.md
├── HANDOVER.md
├── FILE_INVENTORY.md
├── RELEASE_NOTES.md
├── requirements.txt
├── ai/                          (Phase 6, frozen)
│   ├── __init__.py
│   ├── base.py
│   ├── outreach_generator.py
│   └── prompts.py
├── api/                         (Phase 2, frozen)
│   ├── __init__.py
│   ├── places_client.py
│   └── places_models.py
├── audit/                       (Phase 3, frozen)
│   ├── __init__.py
│   ├── base.py
│   └── website_audit.py
├── checkpoint/                  (Phase 7, new -- see PRD discrepancy note below)
│   ├── __init__.py
│   └── manager.py
├── config/
│   ├── __init__.py
│   ├── logging_config.py      (Phase 1, frozen)
│   ├── retry.py                (Phase 4, frozen)
│   └── settings.py            (Phase 1, frozen)
├── data/
│   ├── checkpoints/.gitkeep
│   ├── exports/.gitkeep
│   └── raw/.gitkeep
├── docs/
│   └── adr/                     (7 ADRs, see docs/adr/README.md)
├── domain/                      (Phase 1, frozen)
│   ├── __init__.py
│   ├── exceptions.py
│   └── models.py
├── export/                      (Phase 5, frozen)
│   ├── __init__.py
│   ├── base.py
│   └── excel_exporter.py
├── scraper/                     (Phase 3, frozen)
│   ├── __init__.py
│   ├── contact_extractor.py
│   └── fetcher.py
├── screenshot/                  (Phase 4, frozen)
│   ├── __init__.py
│   ├── base.py
│   └── capture.py
└── tests/                       (13 files, one per production module)
```

*(`README.md`, `pyproject.toml`, and `app.py` do not exist yet -- assigned to Phase 10 and Phase 8 respectively.)*

## Frozen Files (do not modify without explicit user approval)

All Phase 1-7 files: `domain/models.py`, `domain/exceptions.py`,
`config/settings.py`, `config/logging_config.py`, `config/retry.py`,
`api/places_models.py`, `api/places_client.py`, `scraper/fetcher.py`,
`scraper/contact_extractor.py`, `audit/base.py`, `audit/website_audit.py`,
`screenshot/base.py`, `screenshot/capture.py`, `export/base.py`,
`export/excel_exporter.py`, `ai/base.py`, `ai/prompts.py`,
`ai/outreach_generator.py`, `checkpoint/manager.py`, and all
corresponding test files. `app.py` and `tests/test_app.py` are now frozen -- all of Phase 8
(8A+8B+8C) is approved.

## Pending Decisions / Optional Improvements Awaiting User Sign-Off

1. CTA/contact-page/social-link detection keyword lists in
   `audit/website_audit.py` (Phase 3) -- algorithm not fully specified in
   PRD Section 9.2.
2. Email placeholder-domain filtering in `scraper/contact_extractor.py`
   (Phase 3) -- not PRD-specified.
3. Migrating `api/places_client.py`/`scraper/fetcher.py` to
   `config/retry.py::build_retryer()` (Phase 4) -- would touch frozen
   files.
4. DNS-rebinding (TOCTOU) gap in `scraper/fetcher.py` (ADR-0005).
5. Playwright redirect-chain SSRF protection (ADR-0007) -- accepted
   per Phase 4 approval.
6. AI model selection hardcoded in `ai/outreach_generator.py` (Phase 6)
   rather than a `Settings` field.
7. **New (Phase 7):** `checkpoint/` package location not explicitly in
   PRD Section 4's folder structure -- created following the established
   pattern, flagged for your awareness (not blocking, but noted).
8. **New (Phase 7):** `CheckpointError` defined locally in
   `checkpoint/manager.py` rather than in the frozen
   `domain/exceptions.py` alongside its siblings.
9. **New (Phase 8B):** Export operates on the filtered (not full) lead
   list -- an interpretation choice, not PRD-specified either way.
10. **New (Phase 8B):** AI outreach generation is sequential (not
    thread-pooled) by deliberate choice, extending ADR-0002's reasoning
    rather than contradicting it -- see `INTEGRATION_REPORT.md` step 7.
11. **New (Phase 8C):** Cost estimate constants are still placeholders
    (refined *display*, not refined *accuracy*, this milestone) --
    tracked as an ongoing item, not resolved.
12. **New (Phase 9):** `pandas` is a dead dependency (never imported,
    listed only in the frozen `requirements.txt`) -- omitted from the
    new `pyproject.toml`, but not removed from `requirements.txt`
    itself pending approval.
13. **New (Phase 9):** Real `pip-audit` scan found 4 CVEs in dev-tooling
    (`pytest`, `black`) -- recommend a version-bump pass, not urgent
    (dev-only exposure), pending approval since it touches the frozen
    `requirements.txt`.
14. **New (Phase 9):** `.coverage` still not in `.gitignore` (flagged
    repeatedly since Phase 6) -- a one-line, low-risk fix, still pending
    explicit approval to touch the frozen file.

## Known Technical Debt (cumulative, all phases)

- Runtime Python is 3.12.3 in the dev sandbox, not the PRD-pinned 3.13.
- Structured logging `extra={}` fields not yet rendered by the current
  plain-text log formatter.
- `RunConfig.radius_m` accepted but not yet applied to Places API
  requests (needs geocoding).
- DNS-rebinding gap in `fetcher.py` (ADR-0005).
- Playwright SSRF protection is initial-URL-only (ADR-0007, accepted).
- Retry-builder duplication across `api/places_client.py`/
  `scraper/fetcher.py` vs. `config/retry.py` (4 of 6 modules now share
  the helper; 2 oldest holdouts remain).
- AI model string hardcoded (Phase 6).
- Checkpoint completeness check does not account for screenshot capture
  outcome (Phase 7, documented simplification in `get_incomplete_leads`).

## Repository Integrity

Last integrity check: before Phase 7 (this session). Found and fixed:
`FILE_INVENTORY.md` didn't list itself and had stale "awaiting approval"
statuses for already-approved Phase 6 files; Phases 1-5 export zips
lacked `MANIFEST.md`/`FILE_INVENTORY.md` (retroactively added, all 6
zips now uniform). No frozen files found modified out of order
(verified via mtimes).
