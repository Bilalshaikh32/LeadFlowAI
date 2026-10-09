"""Tests for checkpoint.manager.

Uses real file I/O against tmp_path -- no mocking needed, this is pure
local persistence, not network or browser automation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from checkpoint.manager import (
    CheckpointError,
    CheckpointManager,
    generate_run_id,
    get_incomplete_leads,
)
from domain.models import AuditResult, Business, Lead, OutreachDraft, RunConfig


def _config(**overrides: object) -> RunConfig:
    defaults: dict[str, object] = {
        "keyword": "dentist",
        "location": "Karachi",
        "radius_m": 5000,
        "max_results": 10,
        "run_audit": True,
        "generate_outreach": True,
    }
    defaults.update(overrides)
    return RunConfig(**defaults)  # type: ignore[arg-type]


def _lead(
    *,
    with_audit: bool = False,
    with_draft: bool = False,
    with_screenshot: bool = False,
    with_contacts: bool = False,
) -> Lead:
    business = Business(place_id="p1", name="Test Biz", address="1 Main St")
    audit = (
        AuditResult(
            url="https://test.example",
            has_https=True,
            has_title=True,
            has_meta_desc=True,
            has_contact_page=True,
            has_social_links=False,
            has_cta=True,
            mobile_friendly=True,
            score=85,
        )
        if with_audit
        else None
    )
    draft = (
        OutreachDraft(
            subject="Hi", body="Body text.", generated_at=datetime(2026, 1, 1, tzinfo=UTC)
        )
        if with_draft
        else None
    )
    lead = Lead(
        business=business,
        audit=audit,
        draft=draft,
        screenshot_path=Path("/tmp/shot.png") if with_screenshot else None,
    )
    if with_contacts:
        lead.contacts = ["hi@test.example", "021-1234567"]
    return lead


# -- generate_run_id ----------------------------------------------------


def test_generate_run_id_is_deterministic() -> None:
    """The same config should always produce the same run_id."""
    config = _config()

    assert generate_run_id(config) == generate_run_id(config)


def test_generate_run_id_differs_for_different_configs() -> None:
    """Different search parameters should produce different run_ids."""
    id_a = generate_run_id(_config(keyword="dentist"))
    id_b = generate_run_id(_config(keyword="restaurant"))

    assert id_a != id_b


def test_generate_run_id_is_filesystem_safe() -> None:
    """The run_id should be a plain hex string, safe as a filename."""
    run_id = generate_run_id(_config())

    assert run_id.isalnum()
    assert len(run_id) == 16


# -- get_incomplete_leads -------------------------------------------------


def test_get_incomplete_leads_returns_leads_missing_audit() -> None:
    """A lead missing audit (when required) should be considered incomplete."""
    config = _config(run_audit=True, generate_outreach=False)
    complete_lead = _lead(with_audit=True)
    incomplete_lead = _lead(with_audit=False)

    result = get_incomplete_leads([complete_lead, incomplete_lead], config)

    assert result == [incomplete_lead]


def test_get_incomplete_leads_returns_leads_missing_draft() -> None:
    """A lead missing draft (when required) should be considered incomplete."""
    config = _config(run_audit=False, generate_outreach=True)
    complete_lead = _lead(with_draft=True)
    incomplete_lead = _lead(with_draft=False)

    result = get_incomplete_leads([complete_lead, incomplete_lead], config)

    assert result == [incomplete_lead]


def test_get_incomplete_leads_ignores_stages_not_requested() -> None:
    """A lead missing draft should NOT count as incomplete if outreach wasn't requested."""
    config = _config(run_audit=True, generate_outreach=False)
    lead = _lead(with_audit=True, with_draft=False)

    result = get_incomplete_leads([lead], config)

    assert result == []


def test_get_incomplete_leads_empty_when_all_complete() -> None:
    """No leads should be returned if every requested stage is done for all leads."""
    config = _config(run_audit=True, generate_outreach=True)
    lead = _lead(with_audit=True, with_draft=True)

    result = get_incomplete_leads([lead], config)

    assert result == []


# -- CheckpointManager: save / load round-trip ---------------------------


def test_save_creates_checkpoint_file(tmp_path: Path) -> None:
    """save() should create a JSON file at the expected path."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)

    path = manager.save("run-1", [_lead()])

    assert path.exists()
    assert path.name == "run-1.json"


def test_save_creates_checkpoint_directory_if_missing(tmp_path: Path) -> None:
    """save() should create the checkpoint directory if it doesn't exist yet."""
    checkpoint_dir = tmp_path / "nested" / "checkpoints"
    manager = CheckpointManager(checkpoint_dir=checkpoint_dir)

    manager.save("run-1", [_lead()])

    assert checkpoint_dir.exists()


def test_load_returns_none_when_no_checkpoint_exists(tmp_path: Path) -> None:
    """load() should return None (not raise) when no checkpoint exists yet."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)

    result = manager.load("nonexistent-run")

    assert result is None


def test_save_then_load_round_trips_business_fields(tmp_path: Path) -> None:
    """A saved and reloaded lead should have identical business fields."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead()

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].business.name == "Test Biz"
    assert loaded[0].business.place_id == "p1"


def test_save_then_load_round_trips_audit(tmp_path: Path) -> None:
    """A saved and reloaded lead should have identical audit data."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead(with_audit=True)

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].audit is not None
    assert loaded[0].audit.score == 85
    assert loaded[0].audit.has_https is True


def test_save_then_load_round_trips_none_audit(tmp_path: Path) -> None:
    """A lead with no audit yet should round-trip as audit=None, not error."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead(with_audit=False)

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].audit is None


def test_save_then_load_round_trips_draft_and_timestamp(tmp_path: Path) -> None:
    """A saved and reloaded lead should have identical draft data, including timestamp."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead(with_draft=True)

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].draft is not None
    assert loaded[0].draft.subject == "Hi"
    assert loaded[0].draft.generated_at == datetime(2026, 1, 1, tzinfo=UTC)


def test_save_then_load_round_trips_screenshot_path(tmp_path: Path) -> None:
    """A saved and reloaded lead should have identical screenshot_path."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead(with_screenshot=True)

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].screenshot_path == Path("/tmp/shot.png")


def test_save_then_load_round_trips_contacts(tmp_path: Path) -> None:
    """A saved and reloaded lead should have identical contacts list."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    lead = _lead(with_contacts=True)

    manager.save("run-1", [lead])
    loaded = manager.load("run-1")

    assert loaded is not None
    assert loaded[0].contacts == ["hi@test.example", "021-1234567"]


def test_save_then_load_multiple_leads_preserves_order(tmp_path: Path) -> None:
    """Multiple leads should round-trip in the same order they were saved."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    leads = [
        _lead(with_audit=True),
        Lead(business=Business(place_id="p2", name="Second Biz", address="2 Main St")),
    ]

    manager.save("run-1", leads)
    loaded = manager.load("run-1")

    assert loaded is not None
    assert [lead.business.name for lead in loaded] == ["Test Biz", "Second Biz"]


# -- exists / delete ------------------------------------------------------


def test_exists_returns_false_before_save(tmp_path: Path) -> None:
    """exists() should return False when no checkpoint has been saved."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)

    assert manager.exists("run-1") is False


def test_exists_returns_true_after_save(tmp_path: Path) -> None:
    """exists() should return True after a checkpoint has been saved."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    manager.save("run-1", [_lead()])

    assert manager.exists("run-1") is True


def test_delete_removes_checkpoint_file(tmp_path: Path) -> None:
    """delete() should remove an existing checkpoint file."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    manager.save("run-1", [_lead()])

    manager.delete("run-1")

    assert manager.exists("run-1") is False


def test_delete_is_safe_when_no_checkpoint_exists(tmp_path: Path) -> None:
    """delete() should not raise if there's nothing to delete."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)

    manager.delete("nonexistent-run")  # should not raise


# -- error handling ---------------------------------------------------------


def test_load_raises_checkpoint_error_on_corrupt_json(tmp_path: Path) -> None:
    """A checkpoint file with invalid JSON should raise CheckpointError."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    (tmp_path / "run-1.json").write_text("{not valid json")

    with pytest.raises(CheckpointError):
        manager.load("run-1")


def test_load_raises_checkpoint_error_on_missing_required_field(tmp_path: Path) -> None:
    """A checkpoint file missing required fields should raise CheckpointError."""
    manager = CheckpointManager(checkpoint_dir=tmp_path)
    (tmp_path / "run-1.json").write_text('{"run_id": "run-1", "leads": [{"business": {}}]}')

    with pytest.raises(CheckpointError):
        manager.load("run-1")
