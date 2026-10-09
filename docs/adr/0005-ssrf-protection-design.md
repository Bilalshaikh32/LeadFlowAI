# ADR-0005: SSRF Protection Design

**Status:** Accepted (Phase 3)
**PRD Reference:** Section 16.1 (SSRF Protection), Section 16.2 (Resource Exhaustion Protection)

## Decision
`scraper/fetcher.py` is the single, exclusive choke point for all outbound
HTTP requests to arbitrary (untrusted) business websites. It enforces, in
order, for the initial URL and every redirect hop independently:
1. Positive scheme allowlist (`http`/`https` only).
2. DNS resolution (`socket.getaddrinfo`) followed by IP-range validation
   (`ipaddress` module: loopback/private/link-local/multicast/
   reserved/unspecified all blocked).
3. A hard cap of 3 redirects, `allow_redirects=False` with a manual
   redirect loop so each hop is re-validated from scratch.
4. Request timeout and a streamed max-response-size check (not trusting
   `Content-Length`).

No other module (`audit/`, `ai/`, etc.) is permitted to import `requests`
or `socket` directly — enforced both by code review and by an automated
AST-based test (`test_audit_module_performs_no_network_io`,
`test_contact_extractor_module_performs_no_network_io`).

## Reason
The design review identified SSRF as a real risk: business website URLs
come from an external, untrusted source (Google Places listings), and a
malicious or compromised listing could point at internal infrastructure
(e.g. a cloud metadata endpoint) if fetched naively.

## Alternatives Considered
1. **Blocklist approach (reject known-bad schemes/IPs).** Rejected — a
   blocklist can always miss a case; a positive allowlist for schemes and
   a check-every-property approach for IPs (via `ipaddress`'s built-in
   classification) is strictly safer.
2. **Trust `requests`' built-in `allow_redirects=True` and validate only
   the initial URL.** Rejected — this is the exact gap that lets SSRF
   attacks use a redirect to reach internal targets after an initial
   valid-looking public URL; redirects must be re-validated, not trusted.
3. **Use a third-party SSRF-protection library.** Considered but not
   adopted for v1 — the required checks are a small, well-understood
   surface area (stdlib `ipaddress` + `socket` cover it), and adding an
   external dependency for this was judged not worth it versus a ~250-line
   in-house implementation that's fully unit-tested.

## Pros
- Single choke point makes the security property easy to reason about and
  easy to test exhaustively (20 dedicated SSRF tests).
- Structural enforcement (the AST-based "no network imports in audit/"
  tests) catches regressions automatically, not just at code-review time.

## Cons
- **Known residual gap, not fully closed:** DNS-rebinding (TOCTOU) — the
  validation resolves DNS once via `getaddrinfo`, then `requests` performs
  its own independent resolution when actually connecting. A malicious DNS
  server could theoretically rebind between these two lookups. Fully
  closing this requires pinning the resolved IP into the actual connection
  (e.g. a custom `HTTPAdapter` or `urllib3` connection-pool override) —
  logged as technical debt in the Phase 3 completion review, not silently
  omitted.
- IPv6 edge cases (e.g. IPv4-mapped IPv6 addresses) are handled by the same
  `ipaddress` logic but are not explicitly unit-tested yet.

## Future Impact
Any future module that needs to fetch external content (e.g. a future
sitemap crawler, or expanding beyond the homepage) MUST go through
`SafeFetcher`, never a direct `requests` call. If the DNS-rebinding gap
needs closing (e.g. before a hosted/multi-tenant version), that is a
dedicated follow-up ADR, not a quiet patch.
