"""Tests for audit.website_audit.WebsiteAuditor.

Every check is tested individually with fixture HTML, plus the scoring
formula's arithmetic. No network access -- html is passed in directly.
"""

from __future__ import annotations

from audit.website_audit import WebsiteAuditor

FULL_GOOD_PAGE = """
<html>
<head>
    <title>Bright Smile Dental - Your Local Dentist</title>
    <meta name="description" content="Family dentistry in Karachi.">
    <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
    <a href="https://facebook.com/brightsmile">Facebook</a>
    <a href="/contact">Contact Us</a>
    <button>Book Now</button>
</body>
</html>
"""

EMPTY_PAGE = "<html><head></head><body></body></html>"


def test_audit_full_good_page_scores_100() -> None:
    """A page passing every check should score the full 100 points."""
    auditor = WebsiteAuditor()

    result = auditor.audit("https://brightsmile.example", FULL_GOOD_PAGE)

    assert result.has_https is True
    assert result.has_title is True
    assert result.has_meta_desc is True
    assert result.has_contact_page is True
    assert result.has_social_links is True
    assert result.has_cta is True
    assert result.mobile_friendly is True
    assert result.score == 100


def test_audit_empty_page_scores_low_but_https_if_url_is_https() -> None:
    """An empty page over HTTPS should only get the HTTPS points (20)."""
    auditor = WebsiteAuditor()

    result = auditor.audit("https://barebones.example", EMPTY_PAGE)

    assert result.has_https is True
    assert result.has_title is False
    assert result.has_meta_desc is False
    assert result.has_contact_page is False
    assert result.has_social_links is False
    assert result.has_cta is False
    assert result.mobile_friendly is False
    assert result.score == 20


def test_audit_http_url_has_https_false() -> None:
    """A plain http:// URL should fail the HTTPS check."""
    auditor = WebsiteAuditor()

    result = auditor.audit("http://insecure.example", EMPTY_PAGE)

    assert result.has_https is False


def test_audit_detects_title() -> None:
    """A non-empty <title> should be detected."""
    auditor = WebsiteAuditor()
    html = "<html><head><title>My Business</title></head><body></body></html>"

    result = auditor.audit("https://example.com", html)

    assert result.has_title is True


def test_audit_empty_title_does_not_count() -> None:
    """An empty <title></title> should not count as having a title."""
    auditor = WebsiteAuditor()
    html = "<html><head><title>   </title></head><body></body></html>"

    result = auditor.audit("https://example.com", html)

    assert result.has_title is False


def test_audit_detects_meta_description() -> None:
    """A meta description with content should be detected."""
    auditor = WebsiteAuditor()
    html = '<html><head><meta name="description" content="A great business."></head></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_meta_desc is True


def test_audit_meta_description_with_empty_content_does_not_count() -> None:
    """A meta description tag with empty content should not count."""
    auditor = WebsiteAuditor()
    html = '<html><head><meta name="description" content=""></head></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_meta_desc is False


def test_audit_detects_contact_page_via_link_text() -> None:
    """A link with 'contact' in its text should be detected as a contact page."""
    auditor = WebsiteAuditor()
    html = '<html><body><a href="/reach-us">Contact</a></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_contact_page is True


def test_audit_detects_contact_page_via_form() -> None:
    """A form with an email input should be detected as a contact form."""
    auditor = WebsiteAuditor()
    html = '<html><body><form><input type="email"></form></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_contact_page is True


def test_audit_detects_social_links() -> None:
    """A link to a known social domain should be detected."""
    auditor = WebsiteAuditor()
    html = '<html><body><a href="https://instagram.com/biz">Follow us</a></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_social_links is True


def test_audit_unrelated_link_is_not_social() -> None:
    """A link to an unrelated domain should not count as a social link."""
    auditor = WebsiteAuditor()
    html = '<html><body><a href="https://example-blog.com">Blog</a></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_social_links is False


def test_audit_detects_cta_button() -> None:
    """A button with CTA-style text should be detected."""
    auditor = WebsiteAuditor()
    html = "<html><body><button>Get Started</button></body></html>"

    result = auditor.audit("https://example.com", html)

    assert result.has_cta is True


def test_audit_generic_link_is_not_cta() -> None:
    """A generic link with no action-oriented text should not count as a CTA."""
    auditor = WebsiteAuditor()
    html = '<html><body><a href="/about">About</a></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.has_cta is False


def test_audit_detects_mobile_viewport() -> None:
    """A viewport meta tag should be detected."""
    auditor = WebsiteAuditor()
    html = '<html><head><meta name="viewport" content="width=device-width"></head></html>'

    result = auditor.audit("https://example.com", html)

    assert result.mobile_friendly is True


def test_audit_score_matches_prd_weight_table() -> None:
    """Score for a page passing only HTTPS + contact page should be 20 + 20 = 40."""
    auditor = WebsiteAuditor()
    html = '<html><body><a href="/contact">Contact</a></body></html>'

    result = auditor.audit("https://example.com", html)

    assert result.score == 40  # 20 (https) + 20 (contact page)


def test_audit_url_is_preserved_in_result() -> None:
    """The audited URL should be echoed back in the AuditResult."""
    auditor = WebsiteAuditor()

    result = auditor.audit("https://mybiz.example/home", EMPTY_PAGE)

    assert result.url == "https://mybiz.example/home"
