# ADR-0002: Concurrency Strategy — Synchronous Pipeline with Bounded Threading

**Status:** Accepted (Phase 1); **resolution confirmed in Phase 4** (see Future Impact)
**PRD Reference:** Section 9.1 (Concurrency Strategy), Section 3 (Performance)

## Decision
The pipeline is synchronous by default, matching Streamlit's execution
model. Only the audit + screenshot stage (the I/O-heavy, embarrassingly
parallel part) uses bounded parallelism via
`concurrent.futures.ThreadPoolExecutor(max_workers=MAX_CONCURRENT_REQUESTS)`.
Playwright's sync API is used, never the async API. No `asyncio` is used
anywhere in v1.

## Reason
The original v1.0 PRD claimed "async/concurrent audits + screenshots"
while the UI framework (Streamlit) runs a synchronous script-rerun model —
a design-review finding of an unresolved, self-contradictory concurrency
model. A decision was needed before any I/O-bound code could be written
consistently.

## Alternatives Considered
1. **Full asyncio pipeline (aiohttp, Playwright async API), with Streamlit
   driving it via `asyncio.run()` wrappers per interaction.** Rejected —
   adds meaningful complexity (event loop lifecycle management inside a
   framework that reruns the whole script on every widget interaction) for
   a batch size (tens of leads) where thread-based concurrency is already
   sufficient.
2. **No concurrency at all — fully sequential.** Rejected — Phase-4/8
   batch runs of 50-100 leads would be unacceptably slow for a dashboard
   tool with a human waiting on a progress bar.

## Pros
- Playwright's sync API composes cleanly with `ThreadPoolExecutor` — no
  event-loop-per-thread bookkeeping.
- Matches Streamlit's own execution model, avoiding a second, incompatible
  concurrency paradigm layered on top.
- `MAX_CONCURRENT_REQUESTS` is one `Settings` field, tunable without code
  changes.

## Cons
- Ceiling on throughput is lower than a fully async pipeline would allow
  at very large batch sizes (not a concern at the PRD's `MAX_LEADS_PER_RUN`
  scale of ≤1000, default 100).
- If a future phase needs true async (e.g. a hosted multi-user version),
  this decision would need to be revisited wholesale, not incrementally.

## Future Impact
`screenshot/capture.py` (Phase 4) and the orchestration loop in `app.py`
(Phase 8) MUST use `ThreadPoolExecutor`, not `asyncio`, for parallelism.
Any future async requirement is an architecture-level change requiring a
new ADR, not a quiet substitution.

**Resolution (Phase 4):** A discrepancy surfaced during Phase 4 between
this ADR/PRD Section 9.6's single-item interface (`capture(url,
output_path) -> Path | None`) and PRD Section 10's Phase 4 roadmap line
item, which mentioned "ThreadPoolExecutor concurrency" as if it belonged
inside `screenshot/capture.py` itself. User decision (explicit, recorded
here): **Option 1 approved** — `PlaywrightScreenshotEngine.capture()`
remains a single-URL primitive with no internal threading.
`ThreadPoolExecutor` batching is deferred entirely to `app.py`'s
orchestration loop in Phase 8, consistent with this ADR's original
reasoning and the PRD Section 9.6 interface signature. The PRD Section 10
roadmap wording is treated as imprecise phrasing, not a binding
architectural requirement — this ADR and the interface signature take
precedence. No code changes were needed to implement this decision, since
Phase 4 was already built this way; this entry exists so a future reader
doesn't reopen a question that was already explicitly settled.

**Update (Phase 4 — discrepancy resolution, user-approved):** PRD Section
10's Phase 4 roadmap line item text mentioned "bounded concurrency via
`ThreadPoolExecutor`" as if it belonged inside `screenshot/capture.py`
itself, which conflicts with this ADR's original decision and with the
single-URL `BaseScreenshotEngine.capture()` interface fixed in PRD Section
9.6. This was flagged as a PRD-vs-code discrepancy at Phase 4 completion
rather than silently resolved either way. **User-approved resolution:**
Section 9.6's interface and this ADR's original reasoning are authoritative
— `screenshot/capture.py`'s `PlaywrightScreenshotEngine.capture()` remains
a single-URL primitive with no internal `ThreadPoolExecutor`.
`ThreadPoolExecutor` batching is applied exclusively at the `app.py`
orchestration layer in Phase 8, wrapping calls to `capture()` (and
`WebsiteAuditor.audit()`) across multiple leads. The PRD Section 10
roadmap phrasing for Phase 4 is acknowledged as imprecise on this point;
the master PRD document itself was not edited (out of scope for this
ADR), but this note is the authoritative resolution going forward.
