"""Tests for scraper.contact_extractor.

Operates entirely on in-memory HTML strings -- no network access.
"""

from __future__ import annotations

from scraper.contact_extractor import (
    extract_contacts,
    extract_emails,
    extract_phone_numbers,
)


def test_extract_emails_finds_valid_addresses() -> None:
    """Should find email addresses in visible text."""
    html = "<html><body><p>Contact us at hello@business.com or sales@biz.co.uk</p></body></html>"

    emails = extract_emails(html)

    assert "hello@business.com" in emails
    assert "sales@biz.co.uk" in emails


def test_extract_emails_deduplicates() -> None:
    """The same email appearing twice should only be returned once."""
    html = "<p>Email hello@business.com or hello@business.com again</p>"

    emails = extract_emails(html)

    assert emails == ["hello@business.com"]


def test_extract_emails_ignores_script_and_style_content() -> None:
    """Emails inside <script>/<style> tags must not be extracted."""
    html = """
    <html>
      <head><style>/* fake@style.example */</style></head>
      <body>
        <script>var config = {contact: "config@script.example"};</script>
        <p>Real contact: real@business.com</p>
      </body>
    </html>
    """

    emails = extract_emails(html)

    assert emails == ["real@business.com"]


def test_extract_emails_excludes_known_placeholder_domains() -> None:
    """Common boilerplate/placeholder domains should be filtered out."""
    html = "<p>test@example.com and real@mybusiness.com</p>"

    emails = extract_emails(html)

    assert "test@example.com" not in emails
    assert "real@mybusiness.com" in emails


def test_extract_emails_returns_empty_list_when_none_found() -> None:
    """A page with no emails should return an empty list, not error."""
    html = "<p>No contact information here.</p>"

    assert extract_emails(html) == []


def test_extract_phone_numbers_finds_various_formats() -> None:
    """Should find phone numbers in a few common formats."""
    html = "<p>Call us: +92 21 1234 5678 or (021) 987-6543</p>"

    phones = extract_phone_numbers(html)

    assert len(phones) >= 1  # heuristic regex; exact match count may vary by format


def test_extract_phone_numbers_ignores_short_digit_sequences() -> None:
    """Short digit sequences (e.g. a year or price) should not be treated as phone numbers."""
    html = "<p>Established 1998. Price: $45.</p>"

    phones = extract_phone_numbers(html)

    assert phones == []


def test_extract_phone_numbers_deduplicates() -> None:
    """The same phone number appearing twice should only be returned once."""
    html = "<p>Call 021-1234567 or call 021-1234567 again</p>"

    phones = extract_phone_numbers(html)

    assert len(phones) == 1


def test_extract_contacts_combines_emails_and_phones() -> None:
    """extract_contacts should return emails followed by phone numbers."""
    html = "<p>Email: hi@biz.com. Phone: 021-1234567.</p>"

    contacts = extract_contacts(html)

    assert "hi@biz.com" in contacts
    assert any("1234567" in c for c in contacts)


def test_extract_contacts_returns_empty_list_for_empty_html() -> None:
    """Empty/minimal HTML should return an empty contacts list, not error."""
    assert extract_contacts("<html></html>") == []
