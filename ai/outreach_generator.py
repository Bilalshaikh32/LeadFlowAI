"""Anthropic Claude-based outreach draft generator (ADR-0003).

Implements BaseAIProvider using the Anthropic Messages API
(anthropic>=0.36 SDK -- signature verified against the installed package,
not assumed from memory, per the "never invent APIs" rule). Retry uses
the shared config/retry.py helper (PRD Section 3; ADR-0006 -- this is the
4th consumer of that pattern, reinforcing the extraction decision).
"""

from __future__ import annotations

from datetime import UTC, datetime

import anthropic

from ai.base import BaseAIProvider
from ai.prompts import COMPLIANCE_FOOTER, SYSTEM_PROMPT, build_outreach_prompt
from config.logging_config import get_logger
from config.retry import build_retryer
from config.settings import Settings, get_settings
from domain.exceptions import AIGenerationError
from domain.models import AuditResult, Business, OutreachDraft

logger = get_logger(__name__)

# Model selection is currently hardcoded rather than a Settings field --
# adding a configurable AI_MODEL setting would touch the frozen Phase 1
# config/settings.py file, so this is flagged as an Optional Improvement
# pending approval rather than applied silently (same pattern as prior
# phases' frozen-file constraints).
_MODEL = "claude-sonnet-5"
_MAX_TOKENS = 500

_RETRYABLE_EXCEPTIONS = (
    anthropic.APIConnectionError,
    anthropic.APITimeoutError,
    anthropic.RateLimitError,
    anthropic.InternalServerError,
    anthropic.OverloadedError,
)


def _is_retryable_error(exc: BaseException) -> bool:
    """Only transient Anthropic API failures are retried.

    Args:
        exc: The exception raised by the failed generation attempt.

    Returns:
        True if the call should be retried -- never for auth/bad-request
        errors, which cannot succeed on retry.
    """
    return isinstance(exc, _RETRYABLE_EXCEPTIONS)


class ClaudeOutreachProvider(BaseAIProvider):
    """Generates personalized outreach drafts via the Anthropic Claude API."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        """Initialize the provider.

        Args:
            settings: Validated application settings. Defaults to
                `get_settings()` if not provided.
            client: An `anthropic.Anthropic` client. Injectable for
                testing; defaults to a real client built from
                `settings.anthropic_api_key`.
        """
        self._settings = settings or get_settings()
        self._client = client or anthropic.Anthropic(api_key=self._settings.anthropic_api_key)

    def generate_outreach(self, business: Business, audit: AuditResult) -> OutreachDraft:
        """Generate a personalized outreach draft for a business.

        Args:
            business: The business to draft outreach for.
            audit: Website audit findings to use as talking points.

        Returns:
            An `OutreachDraft` with subject, body (the compliance footer
            is always appended deterministically in code -- PRD Section
            16.5, never left to the model), and generation timestamp.

        Raises:
            AIGenerationError: If the draft cannot be generated after
                retries, or the response cannot be parsed.
        """
        prompt = build_outreach_prompt(business, audit)

        def _do_call() -> anthropic.types.Message:
            return self._client.messages.create(
                model=_MODEL,
                max_tokens=_MAX_TOKENS,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
                timeout=self._settings.request_timeout_seconds,
            )

        try:
            response: anthropic.types.Message = build_retryer(self._settings, _is_retryable_error)(
                _do_call
            )
        except anthropic.AnthropicError as exc:
            logger.error("ai_generation_failed", extra={"business": business.name})
            raise AIGenerationError(
                f"Failed to generate outreach draft for {business.name!r}: {exc}"
            ) from exc

        subject, body = self._parse_response(response, business.name)

        return OutreachDraft(
            subject=subject,
            body=body + COMPLIANCE_FOOTER,
            generated_at=datetime.now(UTC),
        )

    @staticmethod
    def _parse_response(response: anthropic.types.Message, business_name: str) -> tuple[str, str]:
        """Extract SUBJECT/BODY from the model's response text.

        Args:
            response: The raw Anthropic API response.
            business_name: For error-message context only.

        Returns:
            A (subject, body) tuple.

        Raises:
            AIGenerationError: If the response has no text content, or
                doesn't follow the expected SUBJECT:/BODY: format.
        """
        text_blocks = [
            block.text for block in response.content if isinstance(block, anthropic.types.TextBlock)
        ]
        text = "\n".join(text_blocks).strip()
        if not text:
            raise AIGenerationError(f"Empty AI response for {business_name!r}")

        subject = ""
        body_lines: list[str] = []
        in_body = False
        for line in text.splitlines():
            if line.upper().startswith("SUBJECT:"):
                subject = line.split(":", 1)[1].strip()
            elif line.upper().startswith("BODY:"):
                in_body = True
                remainder = line.split(":", 1)[1].strip()
                if remainder:
                    body_lines.append(remainder)
            elif in_body:
                body_lines.append(line)

        body = "\n".join(body_lines).strip()

        if not subject or not body:
            raise AIGenerationError(
                f"Could not parse SUBJECT/BODY from AI response for {business_name!r}"
            )

        return subject, body
