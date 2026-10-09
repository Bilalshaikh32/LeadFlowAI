# ADR-0001: Domain Layer Separation

**Status:** Accepted (Phase 1; documented retroactively in Phase 3)
**PRD Reference:** Section 9.3 (Domain Models), Section 8 (Coding Standards — Clean Architecture)

## Decision
Introduce a `domain/` package (`models.py`, `exceptions.py`) with zero
dependencies on any other LeadFlowAI module. Every other module (`api/`,
`scraper/`, `audit/`, `screenshot/`, `ai/`, `export/`) may depend on
`domain/`, but never on each other directly, and never the reverse.

## Reason
The original v1.0 PRD referenced a `Lead` type in `ExcelExporter.export()`
that was never actually defined anywhere — a design-review finding. A
shared, explicit contract layer was needed so every module agrees on the
shape of `Business`, `AuditResult`, `OutreachDraft`, `Lead`, and
`RunConfig` without importing each other's internals.

## Alternatives Considered
1. **No shared domain layer; each module defines its own local types and
   `app.py` translates between them.** Rejected — pushes translation
   complexity into the orchestration layer and risks silent shape drift
   between modules over time.
2. **Single flat `models.py` at the project root, not a `domain/` package.**
   Rejected — doesn't clearly signal "this is the dependency root" the way
   a dedicated top-level package does, and doesn't leave room for
   `exceptions.py` to live alongside it under one banner.

## Pros
- Makes Dependency Inversion (PRD Section 8) enforceable and testable
  (verified via import-direction checks in every Phase Completion Review),
  not just a stated aspiration.
- One place to change a shared type; every consumer updates automatically.
- Trivial to unit test in isolation (no mocking required — pure dataclasses).

## Cons
- Any change to a domain model is a wider-blast-radius change by design
  (every dependent module may need review) — an intentional tradeoff for
  stability over local convenience.

## Future Impact
Every subsequent phase's ABC interfaces (`BaseAuditor`, `BaseScreenshotEngine`,
`BaseAIProvider`, `BaseExporter`) are defined in terms of `domain/` types
exclusively. This decision is now load-bearing for the rest of the roadmap
and should not be revisited without a full PRD amendment.
