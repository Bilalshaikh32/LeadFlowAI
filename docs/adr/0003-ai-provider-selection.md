# ADR-0003: AI Provider Selection — Anthropic Claude API

**Status:** Accepted (Phase 1); **implemented in Phase 6**
**PRD Reference:** Section 5.1 (Tech Stack), Section 9.6 (BaseAIProvider)

## Decision
Use the Anthropic Claude API (`anthropic` SDK) exclusively for outreach
draft generation. This is fixed, not "the developer's choice."

## Reason
The original v1.0 PRD left the AI provider as "OpenAI/Anthropic/local
model — your choice," deferring a decision that downstream code (SDK,
auth headers, prompt formatting, error types) directly depends on — a
design-review finding that this ambiguity would force rework once
`ai/outreach_generator.py` was actually written.

## Alternatives Considered
1. **OpenAI API.** Viable alternative with a comparable feature set;
   rejected only to make a firm decision and remove ambiguity from the
   roadmap, not due to any technical deficiency.
2. **Local/self-hosted model.** Rejected for v1 — adds infrastructure
   complexity (model hosting, GPU/CPU requirements) disproportionate to a
   local-first dashboard tool's needs (PRD Section 13 — local-first
   deployment).
3. **Leave it configurable/pluggable from day one via `BaseAIProvider`.**
   Partially adopted — `BaseAIProvider` (PRD Section 9.6) still exists as
   an ABC, so a second provider could be added later without breaking the
   interface. The *default and only* concrete implementation in v1 is
   Anthropic.

## Pros
- Removes a scope-blocking ambiguity before any AI code is written.
- `BaseAIProvider` ABC still leaves the door open for a second provider
  later without an interface redesign.

## Cons
- Single-vendor dependency for v1 — no automatic fallback if the
  Anthropic API has an outage (acceptable for a local, human-supervised
  tool; would need revisiting for a hosted/always-on version).

## Future Impact
`ai/outreach_generator.py` (Phase 6) implements `BaseAIProvider` using the
`anthropic` SDK specifically. `ANTHROPIC_API_KEY` is a required `Settings`
field (Phase 1, already in place). Any future multi-provider support is an
additive change (a second `BaseAIProvider` implementation), not a breaking
one.
