"""Concrete website auditor implementing the PRD Section 9.2 scoring formula.

Operates ONLY on already-fetched HTML text — performs no network I/O.
All fetching goes through `scraper/fetcher.py` (PRD Section 16.1).
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from audit.base import BaseAuditor
from config.logging_config import get_logger
from domain.exceptions import AuditError
from domain.models import AuditResult

logger = get_logger(__name__)

# Named weight constants per PRD Section 9.2 -- sum to 100, tunable in one
# place rather than scattered magic numbers.
_WEIGHT_HTTPS = 20
_WEIGHT_TITLE = 10
_WEIGHT_META_DESC = 10
_WEIGHT_CONTACT_PAGE = 20
_WEIGHT_SOCIAL_LINKS = 15
_WEIGHT_CTA = 15
_WEIGHT_MOBILE_FRIENDLY = 10

_SOCIAL_DOMAINS = {
    "facebook.com",
    "twitter.com",
    "x.com",
    "instagram.com",
    "linkedin.com",
    "youtube.com",
    "tiktok.com",
    "pinterest.com",
}

_CTA_KEYWORDS = {
    "call now",
    "book now",
    "contact us",
    "get started",
    "buy now",
    "sign up",
    "schedule",
    "order now",
    "get a quote",
    "request a quote",
    "book an appointment",
    "call today",
    "learn more",
    "start now",
    "free trial",
    "get in touch",
    "shop now",
}


class WebsiteAuditor(BaseAuditor):
    """Audits a website's HTML for the checks defined in PRD Section 9.2."""

    def audit(self, url: str, html: str) -> AuditResult:
        """Audit a website's HTML and produce a weighted-score result.

        Args:
            url: The URL the HTML was fetched from.
            html: Already-fetched HTML content to audit.

        Returns:
            An `AuditResult` with individual check outcomes and a
            weighted score (0-100).

        Raises:
            AuditError: If the HTML cannot be parsed.
        """
        try:
            soup = BeautifulSoup(html, "html.parser")
        except Exception as exc:  # defensive: html.parser rarely raises
            logger.error("audit_parse_failed", extra={"url": url})
            raise AuditError(f"Could not parse HTML for {url!r}: {exc}") from exc

        has_https = url.strip().lower().startswith("https://")
        has_title = self._has_title(soup)
        has_meta_desc = self._has_meta_description(soup)
        has_contact_page = self._has_contact_page(soup)
        has_social_links = self._has_social_links(soup)
        has_cta = self._has_cta(soup)
        mobile_friendly = self._has_mobile_viewport(soup)

        score = self._compute_score(
            has_https=has_https,
            has_title=has_title,
            has_meta_desc=has_meta_desc,
            has_contact_page=has_contact_page,
            has_social_links=has_social_links,
            has_cta=has_cta,
            mobile_friendly=mobile_friendly,
        )

        return AuditResult(
            url=url,
            has_https=has_https,
            has_title=has_title,
            has_meta_desc=has_meta_desc,
            has_contact_page=has_contact_page,
            has_social_links=has_social_links,
            has_cta=has_cta,
            mobile_friendly=mobile_friendly,
            score=score,
        )

    # -- individual checks --------------------------------------------------

    @staticmethod
    def _has_title(soup: BeautifulSoup) -> bool:
        """Check for a non-empty <title> tag."""
        title = soup.find("title")
        return title is not None and bool(title.get_text(strip=True))

    @staticmethod
    def _has_meta_description(soup: BeautifulSoup) -> bool:
        """Check for a non-empty <meta name="description"> tag."""
        meta = soup.find("meta", attrs={"name": "description"})
        if meta is None:
            return False
        content = meta.get("content")
        return bool(content and str(content).strip())

    @staticmethod
    def _has_contact_page(soup: BeautifulSoup) -> bool:
        """Check for a contact page link or an on-page contact form."""
        for anchor in soup.find_all("a"):
            href = str(anchor.get("href") or "").lower()
            text = anchor.get_text(strip=True).lower()
            if "contact" in href or "contact" in text:
                return True

        for form in soup.find_all("form"):
            if form.find("input", attrs={"type": "email"}) or form.find("textarea"):
                return True

        return False

    @staticmethod
    def _has_social_links(soup: BeautifulSoup) -> bool:
        """Check for at least one link to a known social media domain."""
        for anchor in soup.find_all("a"):
            href = str(anchor.get("href") or "").lower()
            if any(domain in href for domain in _SOCIAL_DOMAINS):
                return True
        return False

    @staticmethod
    def _has_cta(soup: BeautifulSoup) -> bool:
        """Check for a button/link whose text matches a known CTA phrase."""
        for element in soup.find_all(["a", "button"]):
            text = element.get_text(strip=True).lower()
            if any(keyword in text for keyword in _CTA_KEYWORDS):
                return True
        return False

    @staticmethod
    def _has_mobile_viewport(soup: BeautifulSoup) -> bool:
        """Check for a mobile viewport meta tag."""
        meta = soup.find("meta", attrs={"name": "viewport"})
        return meta is not None

    @staticmethod
    def _compute_score(
        *,
        has_https: bool,
        has_title: bool,
        has_meta_desc: bool,
        has_contact_page: bool,
        has_social_links: bool,
        has_cta: bool,
        mobile_friendly: bool,
    ) -> int:
        """Sum weighted points for every passed check (PRD Section 9.2).

        Returns:
            An integer score from 0 to 100.
        """
        score = 0
        if has_https:
            score += _WEIGHT_HTTPS
        if has_title:
            score += _WEIGHT_TITLE
        if has_meta_desc:
            score += _WEIGHT_META_DESC
        if has_contact_page:
            score += _WEIGHT_CONTACT_PAGE
        if has_social_links:
            score += _WEIGHT_SOCIAL_LINKS
        if has_cta:
            score += _WEIGHT_CTA
        if mobile_friendly:
            score += _WEIGHT_MOBILE_FRIENDLY
        return score
