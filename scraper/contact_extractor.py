"""Extract contact information (emails, phone numbers) from HTML text.

Operates ONLY on already-fetched HTML text — this module never performs
any network I/O itself. All fetching goes through `scraper/fetcher.py`
(PRD Section 16.1 — single choke point for outbound requests). Extracted
contacts are personal data (PII); see PRD Section 16.3 for handling rules
enforced at the orchestration layer (Phase 8).
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# Deliberately conservative: requires at least 7 digits total so it doesn't
# match arbitrary number sequences (prices, years, addresses) on a page.
_PHONE_PATTERN = re.compile(r"(?:\+?\d[\d\-.\s()]{6,}\d)")

# Common non-contact "email-like" strings found in page boilerplate
# (image filenames, JS config values) that would otherwise be false
# positives from the regex alone.
_EMAIL_EXCLUDED_DOMAINS = {"example.com", "sentry.io", "wixpress.com"}


def extract_emails(html: str) -> list[str]:
    """Extract unique email addresses from visible page text.

    Args:
        html: Already-fetched HTML content (never fetched by this function).

    Returns:
        A deduplicated, order-preserving list of email addresses found in
        visible text (script/style content is excluded).
    """
    visible_text = _visible_text(html)
    found = _EMAIL_PATTERN.findall(visible_text)

    seen: set[str] = set()
    emails: list[str] = []
    for email in found:
        normalized = email.strip().rstrip(".,;:")
        domain = normalized.split("@")[-1].lower()
        if domain in _EMAIL_EXCLUDED_DOMAINS:
            continue
        if normalized.lower() not in seen:
            seen.add(normalized.lower())
            emails.append(normalized)

    return emails


def extract_phone_numbers(html: str) -> list[str]:
    """Extract unique phone-number-like strings from visible page text.

    Args:
        html: Already-fetched HTML content (never fetched by this function).

    Returns:
        A deduplicated, order-preserving list of phone-number-like strings
        found in visible text. This is a heuristic extraction (regex-based,
        not full libphonenumber validation) — false positives are possible
        for long non-phone digit sequences.
    """
    visible_text = _visible_text(html)
    candidates = _PHONE_PATTERN.findall(visible_text)

    seen: set[str] = set()
    phones: list[str] = []
    for candidate in candidates:
        normalized = candidate.strip()
        digit_count = sum(char.isdigit() for char in normalized)
        if digit_count < 7:
            continue
        if normalized not in seen:
            seen.add(normalized)
            phones.append(normalized)

    return phones


def extract_contacts(html: str) -> list[str]:
    """Extract all contact strings (emails + phone numbers) from HTML.

    This is the primary entry point used by the orchestration layer to
    populate `domain.models.Lead.contacts`.

    Args:
        html: Already-fetched HTML content (never fetched by this function).

    Returns:
        A combined, deduplicated list of emails followed by phone numbers.
    """
    return [*extract_emails(html), *extract_phone_numbers(html)]


def _visible_text(html: str) -> str:
    """Strip script/style content and return visible page text.

    Args:
        html: Raw HTML content.

    Returns:
        Visible text content, with script/style tags excluded so their
        contents (e.g. JS config, CSS) never produce false-positive
        matches.
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text(separator=" ")
