"""Checkpoint/resume mechanism (PRD Section 9.4).

Persists partial `Lead` state per run to `data/checkpoints/{run_id}.json`
so an interrupted batch run can resume without reprocessing already
completed leads.

LOCATION NOTE (flagged per the "report PRD differences" process): PRD
Section 4's folder structure does not explicitly list a `checkpoint/`
package. PRD Section 9.4 fully specifies this behavior, and Section 10's
Phase 7 roadmap line item assigns it as a standalone, independently
testable deliverable -- consistent with every other concern in this
codebase living in its own top-level package (`audit/`, `screenshot/`,
`export/`, `ai/`, `scraper/`, `api/`). This module follows that same
pattern rather than being embedded in a frozen module or deferred
entirely into `app.py` (Phase 8).

EXCEPTION NOTE (also flagged): ideally `CheckpointError` would live in
`domain/exceptions.py` alongside the rest of the `LeadFlowError`
hierarchy (PRD Section 9.5), for full consistency. That file is frozen
(Phase 1), so `CheckpointError` is defined locally here instead, still
inheriting from `domain.exceptions.LeadFlowError` so it remains catchable
by the same generic per-lead handler `app.py` (Phase 8) will use.
Migrating it into `domain/exceptions.py` is an Optional Improvement
pending explicit approval, same pattern as prior phases' frozen-file
constraints.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config.logging_config import get_logger
from domain.exceptions import LeadFlowError
from domain.models import AuditResult, Business, Lead, OutreachDraft, RunConfig

logger = get_logger(__name__)

_CHECKPOINT_DIR = Path("data") / "checkpoints"


class CheckpointError(LeadFlowError):
    """Raised when checkpoint state cannot be written or read.

    See module docstring's "EXCEPTION NOTE" for why this isn't in
    `domain/exceptions.py` alongside its siblings.
    """


def generate_run_id(config: RunConfig) -> str:
    """Generate a deterministic run_id from search parameters.

    Two runs with identical search parameters produce the same run_id,
    so re-submitting the same search can offer to resume rather than
    silently starting a duplicate run from scratch.

    Args:
        config: The run configuration to derive an ID from.

    Returns:
        A 16-character, filesystem-safe, deterministic identifier.
    """
    key = (
        f"{config.keyword}|{config.location}|{config.radius_m}|"
        f"{config.max_results}|{config.run_audit}|{config.generate_outreach}"
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def get_incomplete_leads(leads: list[Lead], config: RunConfig) -> list[Lead]:
    """Filter to leads still needing at least one requested stage.

    A lead is considered complete once every stage requested by `config`
    has produced a result. Screenshot capture has no corresponding
    `RunConfig` toggle in the current domain model, so it is
    deliberately NOT used as a completeness gate here -- flagged as a
    simplification in the Phase 7 completion report, since a lead whose
    screenshot failed (but whose requested audit/draft stages succeeded)
    is still treated as "complete" and won't be automatically retried.

    Args:
        leads: The full set of leads from a loaded checkpoint.
        config: The run configuration that determines which stages are
            required.

    Returns:
        The subset of `leads` that still need at least one requested
        stage completed.
    """
    incomplete: list[Lead] = []
    for lead in leads:
        needs_audit = config.run_audit and lead.audit is None
        needs_draft = config.generate_outreach and lead.draft is None
        if needs_audit or needs_draft:
            incomplete.append(lead)
    return incomplete


class CheckpointManager:
    """Reads and writes per-run checkpoint state to JSON files."""

    def __init__(self, checkpoint_dir: Path = _CHECKPOINT_DIR) -> None:
        """Initialize the manager.

        Args:
            checkpoint_dir: Directory to store checkpoint files in.
                Defaults to `data/checkpoints/` per PRD Section 4.
        """
        self._checkpoint_dir = checkpoint_dir

    def save(self, run_id: str, leads: list[Lead]) -> Path:
        """Persist the current (possibly partial) state of all leads for a run.

        Args:
            run_id: Unique identifier for this run.
            leads: Current state of every lead in the run.

        Returns:
            Path to the written checkpoint file.

        Raises:
            CheckpointError: If the checkpoint cannot be written.
        """
        path = self._checkpoint_path(run_id)
        try:
            self._checkpoint_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "run_id": run_id,
                "leads": [self._lead_to_dict(lead) for lead in leads],
            }
            path.write_text(json.dumps(payload, indent=2))
        except OSError as exc:
            logger.error("checkpoint_save_failed", extra={"run_id": run_id})
            raise CheckpointError(f"Could not write checkpoint for run {run_id!r}: {exc}") from exc

        logger.info("checkpoint_saved", extra={"run_id": run_id, "lead_count": len(leads)})
        return path

    def load(self, run_id: str) -> list[Lead] | None:
        """Load a previously-saved checkpoint, if one exists.

        Args:
            run_id: Unique identifier for the run to resume.

        Returns:
            The saved list of leads, or `None` if no checkpoint exists
            for this `run_id` (this is the normal "fresh run" case, not
            an error).

        Raises:
            CheckpointError: If a checkpoint file exists but cannot be
                read or parsed.
        """
        path = self._checkpoint_path(run_id)
        if not path.exists():
            return None

        try:
            payload = json.loads(path.read_text())
            return [self._lead_from_dict(item) for item in payload["leads"]]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.error("checkpoint_load_failed", extra={"run_id": run_id})
            raise CheckpointError(f"Could not read checkpoint for run {run_id!r}: {exc}") from exc

    def exists(self, run_id: str) -> bool:
        """Check whether a checkpoint exists for the given run_id.

        Args:
            run_id: Unique identifier for the run.

        Returns:
            True if a checkpoint file exists.
        """
        return self._checkpoint_path(run_id).exists()

    def delete(self, run_id: str) -> None:
        """Delete a checkpoint file, if it exists.

        Intended for use after a run completes fully successfully, so
        stale checkpoints don't accumulate indefinitely.

        Args:
            run_id: Unique identifier for the run.
        """
        self._checkpoint_path(run_id).unlink(missing_ok=True)

    # -- internal helpers -------------------------------------------------

    def _checkpoint_path(self, run_id: str) -> Path:
        """Build the checkpoint file path for a given run_id."""
        return self._checkpoint_dir / f"{run_id}.json"

    @staticmethod
    def _lead_to_dict(lead: Lead) -> dict[str, Any]:
        """Serialize a Lead to a JSON-safe dict.

        Args:
            lead: The lead to serialize.

        Returns:
            A dict safe to pass to `json.dumps`.
        """
        business = lead.business
        return {
            "business": {
                "place_id": business.place_id,
                "name": business.name,
                "address": business.address,
                "phone": business.phone,
                "website": business.website,
                "rating": business.rating,
                "review_count": business.review_count,
            },
            "audit": (
                {
                    "url": lead.audit.url,
                    "has_https": lead.audit.has_https,
                    "has_title": lead.audit.has_title,
                    "has_meta_desc": lead.audit.has_meta_desc,
                    "has_contact_page": lead.audit.has_contact_page,
                    "has_social_links": lead.audit.has_social_links,
                    "has_cta": lead.audit.has_cta,
                    "mobile_friendly": lead.audit.mobile_friendly,
                    "score": lead.audit.score,
                }
                if lead.audit is not None
                else None
            ),
            "screenshot_path": (str(lead.screenshot_path) if lead.screenshot_path else None),
            "draft": (
                {
                    "subject": lead.draft.subject,
                    "body": lead.draft.body,
                    "generated_at": lead.draft.generated_at.isoformat(),
                }
                if lead.draft is not None
                else None
            ),
            "contacts": list(lead.contacts),
        }

    @staticmethod
    def _lead_from_dict(data: dict[str, Any]) -> Lead:
        """Deserialize a Lead from a checkpoint dict.

        Args:
            data: A dict previously produced by `_lead_to_dict`.

        Returns:
            The reconstructed `Lead`.

        Raises:
            KeyError: If required fields are missing.
            TypeError: If a field has an unexpected shape.
        """
        business_data = data["business"]
        business = Business(
            place_id=business_data["place_id"],
            name=business_data["name"],
            address=business_data["address"],
            phone=business_data.get("phone"),
            website=business_data.get("website"),
            rating=business_data.get("rating"),
            review_count=business_data.get("review_count"),
        )

        audit_data = data.get("audit")
        audit: AuditResult | None = None
        if audit_data is not None:
            audit = AuditResult(
                url=audit_data["url"],
                has_https=audit_data["has_https"],
                has_title=audit_data["has_title"],
                has_meta_desc=audit_data["has_meta_desc"],
                has_contact_page=audit_data["has_contact_page"],
                has_social_links=audit_data["has_social_links"],
                has_cta=audit_data["has_cta"],
                mobile_friendly=audit_data["mobile_friendly"],
                score=audit_data["score"],
            )

        screenshot_path_str = data.get("screenshot_path")
        screenshot_path = Path(screenshot_path_str) if screenshot_path_str else None

        draft_data = data.get("draft")
        draft: OutreachDraft | None = None
        if draft_data is not None:
            draft = OutreachDraft(
                subject=draft_data["subject"],
                body=draft_data["body"],
                generated_at=datetime.fromisoformat(draft_data["generated_at"]),
            )

        return Lead(
            business=business,
            audit=audit,
            screenshot_path=screenshot_path,
            draft=draft,
            contacts=list(data.get("contacts", [])),
        )
