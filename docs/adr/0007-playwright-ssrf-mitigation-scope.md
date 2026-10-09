# ADR-0007: Playwright SSRF Mitigation Scope (Screenshot Engine)

**Status:** Accepted (Phase 4)
**PRD Reference:** Section 16.1 (SSRF Protection), Section 9.6 (BaseScreenshotEngine)

## Decision
`screenshot/capture.py` performs an initial-URL-only SSRF check
(scheme allowlist + DNS resolution + IP-range blocking, duplicating the
same logic used in `scraper/fetcher.py`) before handing the URL to
Playwright's `page.goto()`. It does **NOT** re-validate redirect targets
during browser navigation the way `fetcher.py` does for plain HTTP
fetches — Playwright's browser network stack is not routed through
`SafeFetcher`, and full protection would require intercepting every
navigation/redirect via Playwright's request-routing API.

## Reason
This gap was discovered while implementing Phase 4: `scraper/fetcher.py`
(ADR-0005) is the SSRF choke point for `requests`-based fetches, but
Playwright makes its own independent browser-level network requests for
screenshot capture — a completely separate code path that PRD Section
16.1's "single choke point" framing didn't originally anticipate covering
two different HTTP client stacks. Silently shipping screenshot capture
with zero SSRF protection would have been a real, meaningful security gap
in a "production-quality" tool; silently building full redirect-chain
interception would have been unapproved scope expansion into a
significantly more complex Playwright routing implementation. This ADR
documents the deliberate middle ground chosen instead.

## Alternatives Considered
1. **No SSRF protection for screenshot capture at all.** Rejected —
   unacceptable given the project's explicit security priorities; a
   malicious business listing's website could point a screenshot request
   at internal infrastructure with zero mitigation.
2. **Full protection matching `fetcher.py`, via Playwright's
   `page.route()` interception of every request (including redirects and
   sub-resources), re-validating each target's resolved IP before
   allowing it to proceed.** Not implemented in Phase 4 — this is a
   materially larger implementation (must handle main-frame navigation,
   redirects, AND every sub-resource request like images/scripts/XHR) and
   was judged out of scope for this phase without explicit approval, per
   the "never silently expand scope" rule. Recommended as a follow-up if
   full parity with `fetcher.py`'s protection level is required.
3. **Import `scraper/fetcher.py`'s private validation functions directly
   into `screenshot/capture.py`.** Rejected — violates the architecture
   rule that sibling modules (`screenshot/`, `scraper/`) may not import
   each other; only `domain/` and `config/` are shared dependencies.
   Duplication (as with ADR-0006's retry pattern) was chosen over
   breaking that rule.

## Pros
- Blocks the most common/naive SSRF attempts (a business listing website
  URL that is itself a private/internal address) with a cheap check
  before any browser is even launched.
- Doesn't violate the sibling-import architecture rule.
- Explicit, documented gap rather than an unnoticed one — a future
  contributor reading this ADR knows exactly what is and isn't protected.

## Cons
- **Known gap:** if a public URL redirects (at the browser-navigation
  level) to an internal address, that redirect is NOT blocked — only the
  originally-requested URL is checked. This is a narrower guarantee than
  `fetcher.py` provides for plain HTML fetching.
- Sub-resource requests (images, scripts, XHR/fetch calls made by the
  page itself) are entirely unchecked — a malicious page could
  potentially trigger internal requests via its own JavaScript that this
  ADR's mitigation does not catch.

## Future Impact
If LeadFlow AI is ever deployed in a context where this residual risk is
unacceptable (e.g. a hosted multi-tenant version processing arbitrary
user-submitted URLs rather than Google-Places-sourced business websites),
implementing full `page.route()`-based interception should be a dedicated
follow-up phase with its own PRD amendment and design review — not a
quiet patch. Until then, this gap is accepted for the local-first,
single-user v1 tool given the source URLs come from Google's own
business listings (lower adversarial-input likelihood than fully
arbitrary user-submitted URLs, though not zero).
