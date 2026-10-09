# LeadFlow AI

LeadFlow AI automates the end-to-end lead generation workflow for outbound
sales and marketing: it finds local businesses, audits their websites for
weaknesses, captures a screenshot as visual proof, drafts a personalized
AI outreach message per lead, and exports everything to a clean Excel
workbook — all from a Streamlit dashboard, no code required to operate it.

**Status:** Phases 1–9 complete and frozen. This is the Phase 10
(Packaging & Docs) release — production-ready.

---

## What it does

1. **Search** — find businesses by keyword + location via the Google
   Places API (New).
2. **Audit** — check each business website for HTTPS, title/meta tags,
   contact page, social links, visible CTA, and mobile viewport support,
   producing a weighted audit score.
3. **Screenshot** — capture a full-page screenshot of each site with
   Playwright, as visual evidence for outreach.
4. **Draft** — generate a short, personalized outreach message per lead
   with Claude, referencing the specific audit findings for that site.
5. **Export** — write everything to a single `.xlsx` workbook with
   hyperlinked screenshots.
6. **Resume** — if a run is interrupted, restart it and already-completed
   leads are skipped automatically.

---

## Requirements

- Python 3.13
- A places-search API key — **either**:
  - [Open Places API](https://app.openplacesapi.com/signup) (default, free, **no credit card**, 10,000 searches/month free) — see [coverage](https://openplacesapi.com/coverage) (19 countries: US, Canada, UK, Ireland, Germany, France, Italy, Spain, Denmark, Japan, South Korea, Singapore, Malaysia, and a few others), **or**
  - [Google Places API](https://developers.google.com/maps/documentation/places/web-service) (New) — requires a billed Google Cloud project, worldwide coverage
- An [Anthropic API](https://console.anthropic.com/) key
- ~200MB disk for Playwright's Chromium download

---

## Setup

```bash
# 1. Clone and enter the project
git clone <your-fork-url> LeadFlowAI
cd LeadFlowAI

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Install the Playwright browser binary (required for screenshots)
playwright install chromium

# 5. Configure your environment
cp .env.example .env
# then open .env and fill in GOOGLE_PLACES_API_KEY and ANTHROPIC_API_KEY
```

### `.env` configuration

All configuration is validated at startup through a single `pydantic`
`Settings` class (`config/settings.py`) — the app will refuse to start
with missing or malformed values rather than fail silently later.

| Variable | Purpose | Default |
|---|---|---|
| `PLACES_PROVIDER` | `openplaces` or `google` — which business-search provider to use. | `openplaces` |
| `OPEN_PLACES_API_KEY` | **Required if `PLACES_PROVIDER=openplaces`.** Free, no card — [sign up](https://app.openplacesapi.com/signup). | — |
| `GOOGLE_PLACES_API_KEY` | **Required if `PLACES_PROVIDER=google`.** Places API (New) key. | — |
| `ANTHROPIC_API_KEY` | **Required.** Claude API key for outreach drafts. | — |
| `LOG_LEVEL` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL` | `INFO` |
| `REQUEST_TIMEOUT_SECONDS` | Timeout for outbound site fetches. | `10` |
| `MAX_RESPONSE_SIZE_MB` | Hard cap on fetched page size. | `5` |
| `PLACES_RATE_LIMIT_PER_SEC` | Places API call rate limit. | `2` |
| `MAX_CONCURRENT_REQUESTS` | Bounded concurrency for audit + screenshot stages. | `5` |
| `MAX_LEADS_PER_RUN` | Hard cap on leads per run (cost control). | `100` |
| `SCREENSHOT_RETENTION_DAYS` | How long screenshots are kept before cleanup. | `30` |
| `USER_AGENT` | Identifies this app to sites it fetches. | `LeadFlowAI/1.0 (+https://github.com/leadflowai)` |
| `RETRY_ATTEMPTS` | Max retry attempts on transient failures. | `3` |
| `RETRY_MULTIPLIER` / `RETRY_MAX_WAIT` | Exponential backoff tuning. | `1.0` / `30.0` |

Never commit your real `.env` — it's already gitignored.

---

## Running it

```bash
streamlit run app.py
```

This opens the dashboard in your browser (`localhost:8501` by default).
From there: enter a keyword + location, review the estimated cost, run
the search, watch progress live, filter/sort results, and export to
Excel when ready.

**This is a local-first tool.** Run it on your own machine so your API
keys are never exposed to a third-party host. See `LeadFlowAI_PRD.md`
Section 13 for future hosted-deployment options.

---

## Folder structure

```
LeadFlowAI/
├── app.py                # Streamlit entry point (orchestration only)
├── config/                # Settings (pydantic) + logging setup
├── domain/                # Data models + exception hierarchy (zero deps)
├── api/                   # Google Places API (New) client
├── scraper/                # Safe HTTP fetch (SSRF-guarded) + contact extraction
├── audit/                  # Website audit scoring
├── screenshot/              # Playwright full-page capture
├── ai/                     # Claude outreach draft generation
├── export/                  # Excel export
├── checkpoint/               # Resume/checkpoint state
├── data/                    # raw cache, checkpoints, exports (gitignored contents)
├── tests/                   # 232 tests, one suite per module
└── docs/adr/                 # 7 Architecture Decision Records
```

Every module sits behind an abstract base class (`Base*` in each
package), so any stage — the AI provider, the exporter, the screenshot
engine — can be swapped without touching the orchestration layer in
`app.py`.

---

## Data handling & privacy (PII disclaimer)

LeadFlow AI extracts publicly-visible emails and phone numbers from
business websites during the audit stage. This is personal data:

- It is used **only** to populate the outreach draft and the Excel
  export for the run that collected it.
- It is **not** persisted beyond that run's checkpoint/export lifecycle —
  clean up `data/checkpoints/` and `data/exports/` periodically if you
  don't need historical runs.
- **You, the user, are responsible** for complying with your
  jurisdiction's data protection laws (e.g. GDPR, PECR, CAN-SPAM) when
  you actually use this contact data to send outreach. This tool
  generates draft messages only — it does not send email, and it adds a
  compliance/sender-identification footer to every draft by default.

---

## Known limitations

- `radius_m` (search radius) is applied when `PLACES_PROVIDER=openplaces`
  (the default — it geocodes `location` and passes the radius straight
  through). With `PLACES_PROVIDER=google`, radius is still **not applied**
  to narrow results — Google Places (New) Text Search is keyword+location
  text only; the app shows a notice about this in the UI for that path.
- Open Places API covers 19 countries (see [coverage](https://openplacesapi.com/coverage))
  — mostly North America, Western Europe, and parts of East/Southeast
  Asia. If your target market falls outside that list, use
  `PLACES_PROVIDER=google` instead (requires Google Cloud billing).
- Playwright's screenshot stage validates every request's *declared*
  target host, but Chromium performs its own independent DNS resolution
  at connect time — a short-TTL DNS-rebinding attack against an
  already-validated hostname is a known, disclosed residual risk (see
  `docs/adr/0007-playwright-ssrf-mitigation-scope.md`).
- `radius`/geocoding aside, this is a v1: no CRM export, no real email
  sending, no multi-language drafts, no persistent database across runs
  — see `LeadFlowAI_PRD.md` Section 14 for the full future-features list.
- `pandas` is listed in `requirements.txt` for historical reasons but is
  not actually used anywhere in the codebase (flagged, not removed,
  pending approval to touch that frozen file).

---

## Development

```bash
pip install -r requirements.txt   # includes dev tooling (pytest, mypy, ruff, black)
playwright install chromium

pytest                             # 232 tests
mypy --strict app.py domain config api scraper audit screenshot export ai checkpoint
ruff check .
black --check .
```

All four checks run in CI on every PR (`.github/workflows/ci.yml`).
Architecture decisions are recorded in `docs/adr/` (7 ADRs); project
history is in `CHANGELOG.md`; current state snapshot is in
`PROJECT_STATE.md`.

---

## License

Proprietary — all rights reserved. Not licensed for redistribution.
