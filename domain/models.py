"""Domain models for LeadFlow AI.

These are the shared data contracts used across every module. `domain/`
has zero dependencies on any other LeadFlowAI module — every other module
depends on `domain/`, never the reverse (PRD Section 8, Clean Architecture).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Business:
    """A business discovered via the Google Places API.

    Attributes:
        place_id: Google Places unique identifier for this business.
        name: Business display name.
        address: Formatted street address.
        phone: Public phone number, if available.
        website: Business website URL, if available.
        rating: Average Google rating (0-5), if available.
        review_count: Number of Google reviews, if available.
    """

    place_id: str
    name: str
    address: str
    phone: str | None = None
    website: str | None = None
    rating: float | None = None
    review_count: int | None = None


@dataclass(frozen=True)
class AuditResult:
    """Result of auditing a business website (PRD Section 9.2 scoring).

    Attributes:
        url: The audited URL.
        has_https: Whether the site is served over HTTPS.
        has_title: Whether a non-empty <title> tag was found.
        has_meta_desc: Whether a meta description tag was found.
        has_contact_page: Whether a contact page or form was found.
        has_social_links: Whether at least one social media link was found.
        has_cta: Whether a visible call-to-action was found.
        mobile_friendly: Whether a mobile viewport meta tag was found.
        score: Weighted score from 0-100, see PRD Section 9.2.
    """

    url: str
    has_https: bool
    has_title: bool
    has_meta_desc: bool
    has_contact_page: bool
    has_social_links: bool
    has_cta: bool
    mobile_friendly: bool
    score: int


@dataclass(frozen=True)
class OutreachDraft:
    """An AI-generated personalized outreach draft.

    Attributes:
        subject: Draft email subject line.
        body: Draft email body, including compliance footer.
        generated_at: Timestamp the draft was generated.
    """

    subject: str
    body: str
    generated_at: datetime


@dataclass
class Lead:
    """A fully-assembled lead combining business, audit, screenshot, and draft.

    Mutable (unlike the other models here) because it is progressively
    filled in stage-by-stage during a run, and is the unit persisted to
    checkpoints (PRD Section 9.4).

    Attributes:
        business: The underlying Business record.
        audit: Website audit result, if the audit stage has run.
        screenshot_path: Path to the captured screenshot, if captured.
        draft: Generated outreach draft, if generated.
        contacts: Extracted emails/phone numbers found on the site (PII —
            see PRD Section 16.3). Uses default_factory so each Lead gets
            its own independent list, not a shared mutable default.
    """

    business: Business
    audit: AuditResult | None = None
    screenshot_path: Path | None = None
    draft: OutreachDraft | None = None
    contacts: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RunConfig:
    """User-provided configuration for a single search/audit run.

    Attributes:
        keyword: Business search keyword (e.g. "dentist").
        location: Search location (e.g. "Karachi, Pakistan").
        radius_m: Search radius in meters (100-50000 per PRD Section 7.1).
        max_results: Max leads to process, capped by MAX_LEADS_PER_RUN.
        run_audit: Whether to run the website audit stage.
        generate_outreach: Whether to run the AI outreach generation stage.
    """

    keyword: str
    location: str
    radius_m: int
    max_results: int
    run_audit: bool = True
    generate_outreach: bool = True
