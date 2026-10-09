"""Tests for export.excel_exporter.ExcelExporter.

Uses real openpyxl objects (no mocking needed -- these are pure local
file I/O operations on a tmp_path, not network calls).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import openpyxl

from domain.models import AuditResult, Business, Lead, OutreachDraft
from export.excel_exporter import _HEADERS, ExcelExporter


def _make_lead(
    *,
    name: str = "Bright Smile Dental",
    website: str | None = "https://brightsmile.example",
    with_audit: bool = True,
    with_draft: bool = True,
    with_screenshot: Path | None = None,
    with_contacts: bool = True,
) -> Lead:
    business = Business(
        place_id="place-1",
        name=name,
        address="1 Main St, Karachi",
        phone="021-1234567",
        website=website,
        rating=4.5,
        review_count=120,
    )
    audit = (
        AuditResult(
            url=website or "",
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
            subject="Quick idea for your website",
            body="Hi there, " + ("x" * 200),  # long body to test truncation
            generated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        if with_draft
        else None
    )
    lead = Lead(business=business, audit=audit, draft=draft, screenshot_path=with_screenshot)
    if with_contacts:
        lead.contacts = ["hi@brightsmile.example", "021-1234567"]
    return lead


def test_export_creates_file_at_output_path(tmp_path: Path) -> None:
    """export() should create a real .xlsx file at the given path."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    result = exporter.export([_make_lead()], output_path)

    assert result == output_path
    assert output_path.exists()


def test_export_creates_parent_directories(tmp_path: Path) -> None:
    """Nonexistent parent directories should be created before saving."""
    exporter = ExcelExporter()
    output_path = tmp_path / "nested" / "dir" / "leads.xlsx"

    exporter.export([_make_lead()], output_path)

    assert output_path.exists()


def test_export_writes_header_row(tmp_path: Path) -> None:
    """The first row should contain the expected column headers."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead()], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    header_row = [cell.value for cell in sheet[1]]
    assert header_row == _HEADERS


def test_export_writes_business_data(tmp_path: Path) -> None:
    """Business fields should be written to the correct columns."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"
    lead = _make_lead(name="Test Biz")

    exporter.export([lead], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    row = [cell.value for cell in sheet[2]]
    assert row[_HEADERS.index("Name")] == "Test Biz"
    assert row[_HEADERS.index("Phone")] == "021-1234567"
    assert row[_HEADERS.index("Rating")] == 4.5


def test_export_writes_audit_score_and_bool_checks(tmp_path: Path) -> None:
    """Audit score and Yes/No check columns should be populated."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(with_audit=True)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    row = [cell.value for cell in sheet[2]]
    assert row[_HEADERS.index("Audit Score")] == 85
    assert row[_HEADERS.index("Has HTTPS")] == "Yes"
    assert row[_HEADERS.index("Has Social Links")] == "No"


def test_export_leaves_audit_columns_blank_when_no_audit(tmp_path: Path) -> None:
    """A lead with no audit result should have blank (not error) audit columns."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(with_audit=False)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    row = [cell.value for cell in sheet[2]]
    assert row[_HEADERS.index("Audit Score")] is None
    assert row[_HEADERS.index("Has HTTPS")] is None


def test_export_website_has_hyperlink(tmp_path: Path) -> None:
    """The Website cell should carry a real hyperlink to the business site."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(website="https://mybiz.example")], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    website_cell = sheet.cell(row=2, column=_HEADERS.index("Website") + 1)
    assert website_cell.hyperlink is not None
    assert website_cell.hyperlink.target == "https://mybiz.example"


def test_export_screenshot_has_hyperlink_when_present(tmp_path: Path) -> None:
    """The Screenshot cell should link to the local screenshot file when present."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"
    screenshot_path = tmp_path / "shots" / "biz.png"
    screenshot_path.parent.mkdir(parents=True)
    screenshot_path.write_bytes(b"fake png bytes")

    exporter.export([_make_lead(with_screenshot=screenshot_path)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    screenshot_cell = sheet.cell(row=2, column=_HEADERS.index("Screenshot") + 1)
    assert screenshot_cell.value == "biz.png"
    assert screenshot_cell.hyperlink is not None
    assert screenshot_cell.hyperlink.target is not None
    assert screenshot_cell.hyperlink.target.startswith("file://")


def test_export_screenshot_column_blank_when_absent(tmp_path: Path) -> None:
    """A lead with no screenshot should have a blank Screenshot cell, not error."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(with_screenshot=None)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    screenshot_cell = sheet.cell(row=2, column=_HEADERS.index("Screenshot") + 1)
    assert screenshot_cell.value in (None, "")


def test_export_truncates_long_draft_body(tmp_path: Path) -> None:
    """A long draft body should be truncated with an ellipsis in the preview column."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(with_draft=True)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    preview = sheet.cell(row=2, column=_HEADERS.index("Draft Preview") + 1).value
    assert len(preview) <= 120
    assert preview.endswith("\u2026")


def test_export_short_draft_body_not_truncated(tmp_path: Path) -> None:
    """A short draft body should be written verbatim, with no ellipsis."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"
    lead = _make_lead(with_draft=False)
    lead.draft = OutreachDraft(
        subject="Hi", body="Short message.", generated_at=datetime(2026, 1, 1, tzinfo=UTC)
    )

    exporter.export([lead], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    preview = sheet.cell(row=2, column=_HEADERS.index("Draft Preview") + 1).value
    assert preview == "Short message."


def test_export_contacts_joined_with_comma(tmp_path: Path) -> None:
    """Contacts list should be joined into a single comma-separated cell."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(with_contacts=True)], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    contacts_cell = sheet.cell(row=2, column=_HEADERS.index("Contacts") + 1).value
    assert "hi@brightsmile.example" in contacts_cell
    assert "021-1234567" in contacts_cell


def test_export_multiple_leads_writes_multiple_rows(tmp_path: Path) -> None:
    """Multiple leads should each get their own row, in order."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"
    leads = [_make_lead(name="Biz A"), _make_lead(name="Biz B"), _make_lead(name="Biz C")]

    exporter.export(leads, output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    names = [sheet.cell(row=r, column=_HEADERS.index("Name") + 1).value for r in (2, 3, 4)]
    assert names == ["Biz A", "Biz B", "Biz C"]


def test_export_empty_lead_list_produces_header_only_sheet(tmp_path: Path) -> None:
    """Exporting an empty list should still produce a valid workbook with just headers."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    assert sheet.max_row == 1  # header row only


def test_export_columns_are_autosized(tmp_path: Path) -> None:
    """Column widths should be set (not left at openpyxl's unset default)."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead(name="A Very Long Business Name For Width Testing")], output_path)

    workbook = openpyxl.load_workbook(output_path)
    sheet = workbook.active
    name_col_letter = "A"  # "Name" is the first header
    assert sheet.column_dimensions[name_col_letter].width is not None
    assert sheet.column_dimensions[name_col_letter].width > 10


def test_export_sheet_is_named_leads(tmp_path: Path) -> None:
    """The worksheet should be titled 'Leads', not the openpyxl default 'Sheet'."""
    exporter = ExcelExporter()
    output_path = tmp_path / "leads.xlsx"

    exporter.export([_make_lead()], output_path)

    workbook = openpyxl.load_workbook(output_path)
    assert workbook.sheetnames == ["Leads"]
