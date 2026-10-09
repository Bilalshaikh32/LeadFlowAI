"""Excel exporter using OpenPyXL (PRD Section 2 requirement #7, Section 9.6).

Exports leads to a single formatted workbook with hyperlinks to business
websites and locally-saved screenshots, and auto-sized columns.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from config.logging_config import get_logger
from domain.exceptions import ExportError
from domain.models import Lead
from export.base import BaseExporter

logger = get_logger(__name__)

_SHEET_TITLE = "Leads"
_DRAFT_PREVIEW_MAX_CHARS = 120
_MAX_COLUMN_WIDTH = 60
_HYPERLINK_FONT = Font(color="0563C1", underline="single")

_HEADERS = [
    "Name",
    "Address",
    "Phone",
    "Website",
    "Rating",
    "Review Count",
    "Audit Score",
    "Has HTTPS",
    "Has Contact Page",
    "Has Social Links",
    "Has CTA",
    "Mobile Friendly",
    "Screenshot",
    "Contacts",
    "Draft Subject",
    "Draft Preview",
]

_WEBSITE_COL = _HEADERS.index("Website") + 1
_SCREENSHOT_COL = _HEADERS.index("Screenshot") + 1


class ExcelExporter(BaseExporter):
    """Exports leads to a single-sheet, formatted Excel workbook."""

    def export(self, leads: list[Lead], output_path: Path) -> Path:
        """Export the given leads to a formatted .xlsx workbook.

        Args:
            leads: The leads to export.
            output_path: Where to save the workbook. Parent directories
                are created if they don't exist.

        Returns:
            `output_path` on success.

        Raises:
            ExportError: If the workbook cannot be built or saved.
        """
        try:
            workbook = Workbook()
            sheet = workbook.active
            if sheet is None:
                raise ExportError("Workbook has no active worksheet")
            sheet.title = _SHEET_TITLE

            self._write_header(sheet)
            for row_index, lead in enumerate(leads, start=2):
                self._write_lead_row(sheet, row_index, lead)

            self._autosize_columns(sheet)

            output_path.parent.mkdir(parents=True, exist_ok=True)
            workbook.save(str(output_path))
        except ExportError:
            raise
        except Exception as exc:  # openpyxl / OS failures
            logger.error("export_failed", extra={"output_path": str(output_path)})
            raise ExportError(f"Could not export leads to {output_path!r}: {exc}") from exc

        logger.info(
            "export_completed",
            extra={"output_path": str(output_path), "lead_count": len(leads)},
        )
        return output_path

    # -- internal helpers -------------------------------------------------

    @staticmethod
    def _write_header(sheet: Worksheet) -> None:
        """Write the header row with bold formatting."""
        for col_index, header in enumerate(_HEADERS, start=1):
            cell = sheet.cell(row=1, column=col_index, value=header)
            cell.font = Font(bold=True)

    def _write_lead_row(self, sheet: Worksheet, row_index: int, lead: Lead) -> None:
        """Write a single lead's data to the given row.

        Args:
            sheet: The worksheet being written to.
            row_index: 1-indexed row number to write to.
            lead: The lead data to write.
        """
        business = lead.business
        audit = lead.audit
        draft = lead.draft

        values: list[str | int | float] = [
            business.name,
            business.address,
            business.phone or "",
            business.website or "",
            business.rating if business.rating is not None else "",
            business.review_count if business.review_count is not None else "",
            audit.score if audit else "",
            self._bool_or_blank(audit.has_https if audit else None),
            self._bool_or_blank(audit.has_contact_page if audit else None),
            self._bool_or_blank(audit.has_social_links if audit else None),
            self._bool_or_blank(audit.has_cta if audit else None),
            self._bool_or_blank(audit.mobile_friendly if audit else None),
            "",  # Screenshot column value set separately below (needs hyperlink)
            ", ".join(lead.contacts),
            draft.subject if draft else "",
            self._truncate(draft.body) if draft else "",
        ]

        for col_index, value in enumerate(values, start=1):
            sheet.cell(row=row_index, column=col_index, value=value)

        website_cell = sheet.cell(row=row_index, column=_WEBSITE_COL)
        if business.website:
            website_cell.hyperlink = business.website
            website_cell.font = _HYPERLINK_FONT

        screenshot_cell = sheet.cell(row=row_index, column=_SCREENSHOT_COL)
        if lead.screenshot_path is not None:
            screenshot_cell.value = lead.screenshot_path.name
            screenshot_cell.hyperlink = lead.screenshot_path.resolve().as_uri()
            screenshot_cell.font = _HYPERLINK_FONT

    @staticmethod
    def _bool_or_blank(value: bool | None) -> str:
        """Render a nullable bool as Yes/No/blank for the spreadsheet."""
        if value is None:
            return ""
        return "Yes" if value else "No"

    @staticmethod
    def _truncate(text: str) -> str:
        """Truncate long text to `_DRAFT_PREVIEW_MAX_CHARS` with an ellipsis."""
        if len(text) <= _DRAFT_PREVIEW_MAX_CHARS:
            return text
        return text[: _DRAFT_PREVIEW_MAX_CHARS - 1].rstrip() + "\u2026"

    @staticmethod
    def _autosize_columns(sheet: Worksheet) -> None:
        """Auto-size each column to fit its longest cell value, capped at a max width."""
        for col_index in range(1, sheet.max_column + 1):
            column_letter = get_column_letter(col_index)
            max_length = 0
            for row in sheet.iter_rows(min_col=col_index, max_col=col_index, values_only=True):
                cell_value = row[0]
                if cell_value is not None:
                    max_length = max(max_length, len(str(cell_value)))
            header_length = len(_HEADERS[col_index - 1])
            sheet.column_dimensions[column_letter].width = min(
                max(max_length + 2, header_length + 2), _MAX_COLUMN_WIDTH
            )
