"""Tests for domain.models.

Most models here are plain frozen dataclasses with no branching logic, so
these tests focus on the two behaviors that are actually load-bearing:
1. Business/AuditResult/OutreachDraft/RunConfig are immutable (frozen=True).
2. Lead.contacts uses default_factory, so each Lead gets its own list
   rather than a shared mutable default (a classic Python dataclass bug).
"""

from __future__ import annotations

import dataclasses

import pytest

from domain.models import Business, Lead, RunConfig


def test_business_is_frozen() -> None:
    """Business fields must not be mutable after construction."""
    business = Business(place_id="p1", name="Test Biz", address="123 St")

    with pytest.raises(dataclasses.FrozenInstanceError):
        business.name = "Changed"  # type: ignore[misc]


def test_run_config_is_frozen() -> None:
    """RunConfig fields must not be mutable after construction."""
    config = RunConfig(keyword="dentist", location="Karachi", radius_m=5000, max_results=10)

    with pytest.raises(dataclasses.FrozenInstanceError):
        config.max_results = 20  # type: ignore[misc]


def test_lead_contacts_default_is_independent_per_instance() -> None:
    """Each Lead's default `contacts` list must not be shared across instances."""
    business = Business(place_id="p1", name="Test Biz", address="123 St")

    lead_a = Lead(business=business)
    lead_b = Lead(business=business)
    lead_a.contacts.append("a@example.com")

    assert lead_a.contacts == ["a@example.com"]
    assert lead_b.contacts == []


def test_lead_defaults_are_none_or_empty() -> None:
    """A freshly-constructed Lead should have all optional stages unset."""
    business = Business(place_id="p1", name="Test Biz", address="123 St")

    lead = Lead(business=business)

    assert lead.audit is None
    assert lead.screenshot_path is None
    assert lead.draft is None
    assert lead.contacts == []
