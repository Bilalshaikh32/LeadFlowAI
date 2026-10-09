# LeadFlow AI — Release Notes

Unlike `CHANGELOG.md` (which lists every file touched, for developers),
this document summarizes each approved phase for a **user/stakeholder**
reading: what changed that's user-visible, what changed architecturally,
what debt was taken on, and what's not yet done. Newest entries first.

---

## Phase 9 — Testing & CI (Pending your approval)

**User-visible changes:**
- None directly — this phase is infrastructure (testing, tooling, CI), not application features.

**Architecture changes:**
- None to the application itself. All tool configuration (formatting, linting, type-checking, testing) consolidated into one `pyproject.toml` instead of scattered command-line flags.
- Automated CI now exists: every future change gets checked automatically, including a real browser-launch test that this project's development environment itself was never able to run.

**Technical debt summary:**
- Found (via a real scan, not a guess) that two development tools — `pytest` and `black` — have known security advisories in the versions currently pinned. Both are dev-only tools, not part of the shipped product, so this is low real-world risk, but it's now documented instead of unknown.
- Confirmed `pandas` was listed as a dependency but never actually used anywhere in the code — harmless, but worth cleaning up.

**Known limitations:**
- This project's own development environment could not reach Google's servers or download a real web browser to test against — both are blocked by this sandbox specifically, not a flaw in the code. Talking to Anthropic's servers, on the other hand, *was* tested for real and confirmed working. The new CI pipeline is specifically built to close the remaining gap once this code runs somewhere with normal internet access.

---

## Phase 8C — Dashboard Polish (Approved 2026-08-06)

**User-visible changes:**
- The progress bar now actually moves as websites are processed, instead of just spinning.
- If a previous run is found, you now get a clear choice: resume it, or discard it and start completely fresh.
- If anything goes wrong during a run (a website that won't load, a screenshot that fails), you'll see a summary and can expand the status log to see exactly what happened per business.
- The cost estimate now shows a breakdown (search cost vs. AI writing cost) instead of just one number.

**Architecture changes:**
- None — this milestone was explicitly scoped to polish only, no new modules or architectural decisions.

**Technical debt summary:**
- The cost estimate's underlying numbers are still rough placeholders, not real current pricing — only the *display* was refined this milestone, not the accuracy.

**Known limitations:**
- Still no true end-to-end browser test possible in this environment (no live display) — the closest available substitute (chaining every real function together with only the network/AI boundaries mocked) was added instead, and that limitation is documented rather than glossed over.

---

## Phase 8B — Full Pipeline Integration (Approved 2026-08-04)

**User-visible changes:**
- The dashboard is now actually functional end to end: search for businesses, watch them get fetched/audited/screenshotted, get AI outreach drafts written, and download a real Excel file — all from the browser.
- If you re-run the same search while a previous run is still in progress or was interrupted, LeadFlow AI now offers to pick up where it left off instead of starting over.
- Results can be filtered by rating, whether they have a website, and audit score — and the Excel export respects those filters.

**Architecture changes:**
- `app.py` now connects every module built in Phases 2-7 into one working pipeline, using the parallel-processing approach decided back in Phase 1/4 (ADR-0002) for the slow steps (visiting websites and taking screenshots), while keeping the AI email-writing step one-at-a-time since it costs real money per call.

**Technical debt summary:**
- The "download" button always writes to the same filename, overwriting the previous export — no history of past exports yet.
- The Excel export includes only whatever's currently showing in the filtered table, not necessarily every lead found — a reasonable-but-unspecified interpretation, flagged for your awareness.

**Known limitations:**
- No live progress bar or detailed status yet during a run (just spinner text) — that's the next milestone (8C).
- Error messages during a run are logged but not yet shown prominently in the UI — also 8C scope.

---

## Phase 8A — Dashboard Skeleton (Approved 2026-08-03)

**User-visible changes:**
- The first visible part of the actual dashboard now exists: a search form (business keyword, location, radius, how many results, whether to run the audit/AI stages), with a cost estimate shown before anything runs. Nothing runs yet — clicking "Run" doesn't do anything, on purpose, until Phase 8B.

**Architecture changes:**
- `app.py` created — confirmed as the only file in the entire codebase allowed to import the dashboard framework (Streamlit), matching a rule set all the way back in Phase 1.

**Technical debt summary:**
- The cost estimate shown is a rough placeholder number, not yet based on real, current Google/Anthropic pricing — refining that is planned for the polish milestone (8C).

**Known limitations:**
- Nothing is wired together yet. This milestone is intentionally just the shell — Phase 8B is where the search form actually starts doing something.

---

## Phase 7 — Checkpoint/Resume Mechanism (Approved 2026-08-02)

**User-visible changes:**
- If a batch run gets interrupted (browser closed, app crashed, connection lost), LeadFlow AI can now save its progress and pick back up later instead of starting the whole search over.

**Architecture changes:**
- New `checkpoint/` module. This wasn't explicitly named as a top-level folder in the original plan, but the behavior was fully specified — added it following the same "one concern, one module" pattern used everywhere else in the app, and flagged the gap for the record rather than quietly deciding on my own.

**Technical debt summary:**
- The "is this lead done yet?" check doesn't currently account for whether its screenshot succeeded — only whether the audit and AI draft (if requested) are done. A lead whose screenshot failed will still be treated as "complete" and won't be automatically retried. Documented, not yet fixed.
- The error type for checkpoint failures lives in a slightly different place than its siblings, for the same "don't touch already-approved files" reason as the AI model setting in Phase 6.

**Known limitations:**
- Nothing in the dashboard actually calls this yet — that wiring happens in Phase 8.

---

## Phase 6 — AI Integration (Approved 2026-08-02)

**User-visible changes:**
- LeadFlow AI can now generate a personalized outreach email draft (subject + body) for each business, using the Anthropic Claude API and referencing that business's specific website weaknesses as talking points.
- Every generated draft automatically includes a sender-identification footer, so nothing goes out looking like an anonymous cold email by default.

**Architecture changes:**
- New `ai/` module implementing the `BaseAIProvider` interface decided back in Phase 1 (ADR-0003).
- The shared retry helper (`config/retry.py`, introduced Phase 4) now has 4 consumers across the codebase, confirming it was the right thing to extract.

**Technical debt summary:**
- The AI model (`claude-sonnet-5`) is hardcoded rather than user-configurable — making it configurable would require touching a frozen Phase 1 file, so it's flagged for a future approved change rather than done silently.

**Known limitations:**
- Draft generation happens one business at a time — batching/parallelizing multiple AI calls is orchestration-layer work, not yet built (Phase 8).
- No cost estimate is shown yet for AI usage — that's part of the dashboard (Phase 8), not this phase.

---

## Phase 5 — Export Engine (Approved 2026-08-02)

**User-visible changes:**
- Leads can now be exported to a real Excel (`.xlsx`) file: one row per business, with clickable links to the business website and to its saved screenshot, an audit score column, and a preview of the AI outreach draft.

**Architecture changes:**
- New `export/` module implementing the `BaseExporter` interface (PRD Section 9.6).

**Technical debt summary:**
- None new this phase.

**Known limitations:**
- Only a single "Leads" sheet is produced (PRD allowed either a merged sheet or separate Leads/Audit sheets — merged was chosen for simplicity; not yet user-configurable).

---

## Phase 4 — Screenshot Engine (Approved 2026-08-02)

**User-visible changes:**
- LeadFlow AI can now capture a full-page screenshot of each business's website automatically.

**Architecture changes:**
- New `screenshot/` module using Playwright (headless Chromium).
- Resolved a previously-open question (from the original design review) about where batch concurrency belongs: confirmed it lives in the not-yet-built dashboard layer (Phase 8), not inside the screenshot engine itself.
- Extracted a shared retry-policy helper (`config/retry.py`) used by multiple modules.

**Technical debt summary:**
- Screenshot capture has its own, narrower security check than the main website-fetching code — it catches the most common risk (a malicious/internal URL) but not every edge case a redirect could introduce. Documented and accepted as a reasonable tradeoff for now.

**Known limitations:**
- No batching yet — screenshots are captured one at a time until Phase 8's dashboard wires up parallel processing.

---

## Phase 3 — Safe Fetching & Website Audit (Approved 2026-08-02)

**User-visible changes:**
- LeadFlow AI can now safely visit a business's website and score it on 7 factors (HTTPS, page title, meta description, contact page, social links, call-to-action, mobile-friendliness) to produce a 0-100 audit score.
- Contact emails/phone numbers found on a business's site are automatically extracted.

**Architecture changes:**
- New `scraper/` and `audit/` modules. All website-fetching goes through one carefully-guarded module so the rest of the app never talks to the internet directly.

**Technical debt summary:**
- A narrow, technical security edge case remains open (a sophisticated attacker controlling DNS could theoretically still cause issues) — documented, not yet closed, judged low-risk for a locally-run tool processing Google's own business listings.

**Known limitations:**
- The exact rules for what counts as a "contact page" or a "clear call-to-action" are reasonable first-pass heuristics, not a fully specified algorithm — may need tuning once real audits are reviewed.

---

## Phase 2 — Google Places Integration (Approved 2026-08-02)

**User-visible changes:**
- LeadFlow AI can now search for real businesses via Google's Places API and pull back name, address, phone, website, rating, and review count.

**Architecture changes:**
- New `api/` module, built specifically against Google's current Places API (not the older, deprecated version).

**Technical debt summary:**
- None new this phase.

**Known limitations:**
- The search radius setting is accepted but not yet actually applied to narrow results (needs a geocoding step not yet built) — flagged, not silently ignored.

---

## Phase 1 — Project Setup & Domain Layer (Approved 2026-08-02)

**User-visible changes:**
- None yet — this phase is the internal foundation (data structures, configuration, logging) everything else is built on.

**Architecture changes:**
- Established the core project structure: a shared "domain" layer that every other part of the app depends on, ensuring consistent data shapes throughout.
- Settled several open design questions from the original plan: how concurrency will work, which AI provider to use, validated configuration via environment variables.

**Technical debt summary:**
- Log messages carry extra structured detail internally, but the current plain-text log format doesn't display it yet — a minor polish item for later.

**Known limitations:**
- No functionality yet — this is scaffolding only.
