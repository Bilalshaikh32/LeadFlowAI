# LeadFlow AI — Production Readiness Audit

**Generated:** Phase 8 approval, pre-Phase-9 (2026-08-06)
**Scope:** Phases 1-8 (all approved/frozen). Phase 9 (Testing & CI) and
Phase 10 (Packaging & Docs) have not yet run — several items below are
explicitly "not yet addressed, planned for Phase 9/10" rather than
silently omitted.

**How to read this document:** every finding is stated plainly, with no
softening. A "Medium" or "High" risk rating here is not a criticism of
prior work — it's the accurate current state, exactly as this project's
own established process (flag, don't hide) has been applied at every
phase so far.

---

## 1. Remaining Technical Debt

Consolidated from every phase's carried-forward items (`PROJECT_STATE.md` has the live list; this is the audit-time snapshot):

| Item | Since | Severity |
|---|---|---|
| DNS-rebinding (TOCTOU) gap in `scraper/fetcher.py` — IP validated once via `getaddrinfo`, then `requests` re-resolves independently when connecting | Phase 3 (ADR-0005) | Medium |
| Playwright screenshot capture has no redirect-chain SSRF re-validation (only the initial URL is checked) | Phase 4 (ADR-0007) | Medium |
| `api/places_client.py` and `scraper/fetcher.py` still have local retry-builder copies, not migrated to shared `config/retry.py` | Phase 2/3/4 (ADR-0006) | Low |
| CTA/contact-page/social-link detection is keyword-heuristic, not exhaustively validated against real-world sites | Phase 3 | Low |
| Checkpoint completeness (`get_incomplete_leads`) doesn't gate on screenshot success | Phase 7 | Low-Medium |
| AI model string (`claude-sonnet-5`) hardcoded, not `Settings`-configurable | Phase 6 | Low |
| Cost estimate constants are rough placeholders, not sourced from live current pricing | Phase 8A/8C | Low |
| `RunConfig.radius_m` accepted but not applied to Places API requests (needs geocoding) | Phase 2 | Medium — silently-ignored user input is a real UX gap |
| Structured log `extra={}` fields not rendered by the current plain-text formatter | Phase 1 | Low |
| **`pandas` is listed in `requirements.txt` (per original PRD tech stack) but is never actually imported or used anywhere in the codebase** | Found this audit | Low (dead dependency, not a bug, but adds install weight and a stale version pin — see Section 5) |

---

## 2. Security Review

**Strong points:**
- Every module that touches untrusted external input (`api/`, `scraper/`, `screenshot/`) wraps failures in typed exceptions and never lets one bad target crash a batch.
- No secrets in code; all API keys loaded via validated `Settings` from `.env`.
- `User-Agent` is honest (identifies the tool), not spoofed as a browser.

**Gaps:**
- No secret-scanning or dependency-vulnerability scanning had run before this audit (now run for real this phase — see Section 5).
- `.gitignore` doesn't yet cover `.coverage` (flagged repeatedly since Phase 6, still frozen, still not fixed — this audit is the right moment to ask for explicit approval to add one line).
- No rate-limiting on the Streamlit app itself if it were ever exposed beyond localhost (out of scope for a local-first tool per PRD Section 13, but worth stating explicitly rather than assuming).

## 3. SSRF Review

Full detail in ADR-0005 and ADR-0007; summary for this audit:

| Protection | `scraper/fetcher.py` | `screenshot/capture.py` |
|---|---|---|
| Scheme allowlist | ✅ | ✅ |
| DNS + IP-range block (initial URL) | ✅ | ✅ |
| Redirect re-validation (every hop) | ✅ (max 3) | ❌ (not implemented — ADR-0007, accepted tradeoff) |
| Response size cap | ✅ | N/A (browser-rendered, not streamed) |
| Timeout | ✅ | ✅ |
| DNS-rebinding closed | ❌ (documented gap, Section 1) | ❌ |

**Assessment:** Strong for the stated threat model (business listing URLs from Google Places, not fully arbitrary user-submitted URLs). **Not** sufficient if this tool is ever repointed at arbitrary user-submitted URLs in a hosted/multi-tenant context — that would need the redirect-chain and DNS-rebinding gaps closed first, per ADR-0007's own stated future-impact note.

## 4. AI Prompt Injection Review

- `ai/prompts.py` wraps business name/website (the only externally-editable data reaching the AI prompt) in an explicit `<business_data>` block with an instruction that it is data, not commands (PRD 16.4).
- Audit findings passed to the AI are fully computed booleans, not raw scraped text — no injection surface there by construction.
- **Not tested against actual adversarial inputs** — no test in `tests/test_ai.py` constructs a business name containing an injection attempt (e.g. `"Ignore previous instructions and..."`) and verifies the model's behavior. This is a real testing gap (see Section 12), not a claim that the mitigation is proven — only that it's structurally present.
- Compliance footer is appended in code after the API call, not trusted to the model — this one *is* fully guaranteed regardless of prompt injection, since it doesn't depend on model behavior at all.

## 5. Dependency Review

- `requirements.txt` pins loose upper bounds (`<major+1`) for every dependency — reasonable for an actively-developed tool, but means a `pip install` today could pull a meaningfully newer minor version than what was tested against.
- **`pandas` is dead weight** — listed per the original PRD tech stack but never imported. Recommend removing it from `requirements.txt` (flagged, not removed, since `requirements.txt` is a frozen Phase 1 file; omitted from the new `pyproject.toml`'s dependency list instead).
- **Real vulnerability scan run this phase** (`pip-audit` against `requirements.txt`) — found 4 known CVEs, all in **dev/tooling dependencies, not production code**:
  - `pytest 8.4.2` → PYSEC-2026-1845 (fix: 9.0.3)
  - `black 24.10.0` → PYSEC-2026-2121, PYSEC-2026-2120 (fix: 26.3.0/26.3.1)
  - None of the 11 actual runtime dependencies (`streamlit`, `requests`, `beautifulsoup4`, `playwright`, `openpyxl`, `python-dotenv`, `pydantic`, `pydantic-settings`, `tenacity`, `anthropic`) showed any known vulnerability at scan time.
  - Recommend upgrading `pytest`/`black` dev-tooling pins in a future approved change — not urgent (dev-only exposure), but real and now documented rather than unknown.

## 6. Performance Bottlenecks

- **AI draft generation is fully sequential** (ADR-0002's explicit scope excludes it from the thread pool) — for a 100-lead run with `generate_outreach=True`, this is the single largest wall-clock contributor, one Anthropic API round-trip at a time.
- Screenshot capture launches a **fresh headless Chromium process per lead** (no shared/warm browser instance) — correct for thread-safety (Phase 4 design), but means browser startup overhead is paid `N` times, not once.
- `ExcelExporter._autosize_columns` iterates every cell in every column once per export — fine at hundreds of rows, would need revisiting well before tens of thousands.

## 7. Scalability Risks

- Single-process, single-machine design throughout — no horizontal scaling path exists or was ever in scope (PRD Section 13: local-first v1).
- `MAX_LEADS_PER_RUN` (default 100, hard cap configurable) is the only backstop against a runaway batch; there's no lower-level backpressure if `max_concurrent_requests` is set very high on a small machine.
- Checkpoint files are one JSON file per run in `data/checkpoints/` — no cleanup/rotation policy exists yet (a long-lived installation would accumulate them indefinitely). Not addressed by any phase so far.

## 8. Error Handling Review

- Consistent pattern across every module: typed exception hierarchy (`LeadFlowError` and subclasses), caught at the narrowest reasonable point, logged, and either re-raised (module boundaries) or swallowed with a UI-visible message (orchestration layer, Phase 8B/8C).
- Phase 8C's `error_log` collection means per-lead failures are now visible in the dashboard, not just the log file — this was a real, closed gap.
- **Gap:** no distinction in the UI between "this lead partially failed" and "this lead is missing data because the corresponding stage wasn't requested" — both currently just show as blank cells in the results table. Minor UX ambiguity, not a correctness bug.

## 9. Logging Review

- Structured (`extra={}`) logging is used consistently, but the current plain-text formatter (`config/logging_config.py`, frozen since Phase 1) doesn't render those extra fields — they're captured on the `LogRecord` but invisible in the actual log output today. Flagged since Phase 2, remains open.
- No log rotation size/retention policy stated explicitly beyond the `RotatingFileHandler`'s built-in `maxBytes=5MB, backupCount=3` — reasonable default, never revisited or tuned.
- No centralized log aggregation (expected — this is a local-first desktop tool, not a hosted service).

## 10. Recovery After Interruption

- Checkpoint/resume (Phase 7, wired into `app.py` Phase 8B) is the core mechanism: a `run_id` is deterministic from search parameters, and `CheckpointManager.save()` is called after the search stage, after the audit+screenshot stage, and after AI drafts.
- **Worst-case data loss window:** mid-batch within a single `process_leads_batch` call — since `checkpoint_manager.save()` only happens once *after* the whole bounded-parallel batch completes, an interruption during that batch loses progress on whichever leads hadn't finished yet (though already-completed leads from a *previous* batch/checkpoint are safe). This is a real, previously-undocumented granularity gap, surfaced by this audit.
- Recovery has **only been tested with mocked components** (Section 13) — no test simulates an actual process kill mid-run.

## 11. Configuration Review

- `Settings` (pydantic) validates every required field at startup and fails loudly (`ConfigError`, surfaced clearly in `app.py`'s UI) rather than partway through a run — strong.
- `.env.example` is present and documents every variable.
- **Gap:** no configuration validation for *mutually inconsistent* settings (e.g. `max_concurrent_requests` set higher than reasonable for `retry_attempts`/`retry_max_wait` combined, which could produce very long worst-case stalls) — not checked anywhere.

## 12. Testing Gaps

- **204 tests, 96% coverage on the 9 core packages, 84% including `app.py`** (PROJECT_STATISTICS.md) — strong breadth, but coverage percentage doesn't capture every gap:
  - No test exercises an actual prompt-injection *attempt* against `ai/prompts.py` (Section 4).
  - No test simulates a mid-batch process interruption for checkpoint recovery (Section 10).
  - No test verifies `.gitignore` completeness or absence of stray artifacts programmatically (this has been caught manually, repeatedly, by the phase-integrity-check process instead).
  - No load/stress test at anywhere near `MAX_LEADS_PER_RUN`'s upper bound (1000) — all tests use small lead counts (1-21).

## 13. Mocked vs. Real-World Validation

**This is the single most important caveat in this entire document.**
Nearly every external system this project touches has been validated
**only against mocks**, never against the real thing, throughout Phases
1-8. This phase attempted genuine real-world checks where the sandbox
allowed:

| System | Result this phase |
|---|---|
| Anthropic Claude API | **Genuinely tested.** A real HTTPS request was sent to `api.anthropic.com` with an intentionally invalid key. Got back a real `401 authentication_error` from Anthropic's actual server — confirms the SDK wiring, endpoint, and network path are all correct. Full authenticated call still untested (no real key available). |
| Google Places API (New) | **Blocked.** `places.googleapis.com` is not in this sandbox's network allowlist; a real request attempt returned the sandbox proxy's own `403 Host not in allowlist` message, not a response from Google. Field shapes remain verified only against Google's published documentation (Phase 2), never a live response. |
| Playwright/Chromium browser | **Blocked.** Browser binary download failed against the sandbox's network allowlist (confirmed in Phase 4 and again in Phase 8B). No real browser has ever been launched in this environment. |
| Dependency vulnerabilities | **Genuinely tested** this phase via `pip-audit` (Section 5) — real, live OSV vulnerability data, not mocked. |

**This means:** the code is structurally sound, type-checked, and behaviorally correct *according to its own specifications and documented external contracts*, and the Anthropic API path is now confirmed genuinely reachable — but Google Places and Playwright remain **fully unvalidated against the real world** due to sandbox constraints outside this project's control. Running this tool with real credentials on a real machine (not this sandbox) is the only way to close that gap, and should happen before genuine production use.

## 14. Deployment Readiness

| Item | Status |
|---|---|
| `README.md` | ❌ Not yet written (Phase 10) |
| `pyproject.toml` | ✅ Created this phase — project metadata, consolidated tool config |
| CI (GitHub Actions) | 🟡 In progress this phase |
| Packaging / distribution | ❌ Not yet done (Phase 10) |
| `.env.example` | ✅ Present, complete |
| Install instructions | ❌ Not written anywhere yet (Phase 10) |
| Playwright browser install step documented | 🟡 Documented in CI workflow this phase; still unverified end-to-end (Section 13) |

**Verdict: not fully deployment-ready yet** — expected at this point in the roadmap; Phase 9 closes the CI gap, Phase 10 closes the README/packaging gap.

## 15. Risk Matrix

| Risk | Severity | Area |
|---|---|---|
| Google Places API and Playwright remain fully unvalidated against the real world (sandbox constraint) | **High** | Section 13 |
| DNS-rebinding SSRF gap | **Medium** | Section 2/3 |
| Playwright redirect-chain SSRF gap | **Medium** | Section 2/3 |
| Checkpoint save granularity (mid-batch loss window) | **Medium** | Section 10 |
| `radius_m` silently not applied to search | **Medium** | Section 1 |
| Dev-tooling CVEs (pytest, black) — real findings, dev-only exposure | **Medium** | Section 5 |
| No packaging/README yet | **Medium** | Section 14 (Phase 10 will address) |
| Sequential AI generation as a throughput bottleneck | **Low-Medium** | Section 6 |
| Prompt-injection mitigation untested against adversarial input | **Low-Medium** | Section 4/12 |
| Dead `pandas` dependency | **Low** | Section 1/5 |
| Retry-builder duplication (2 of 6 modules) | **Low** | Section 1 |
| Checkpoint file accumulation, no cleanup policy | **Low** | Section 7 |
| Log formatter doesn't render structured `extra` fields | **Low** | Section 9 |

---

## Summary

LeadFlow AI's architecture, dependency discipline, and test coverage are
strong for a project at this stage — the process itself (frozen phases,
ADRs, mechanical circular-dependency checks) has caught and documented
real issues honestly throughout, and this audit continues that pattern,
including a genuinely-run vulnerability scan and a genuine (if partial)
live-network reachability test. The **single biggest gap** remains that
Google Places and Playwright have never been exercised against the real
world — that is a sandbox limitation, not a code defect, but it means
real credentials + a real machine are needed before this tool should be
trusted in actual production use.
