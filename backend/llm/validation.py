"""LLM response validation (Task B5).

Providers already surface the two signals that can't be reconstructed
after the fact -- truncation (from ``stop_reason``/``done_reason``) and
connectivity/timeout failures (raised as ``LLMProviderError``, already a
typed exception the pipeline catches). This module adds the one remaining
check: is the returned text itself usable?

Kept as a separate, tiny module rather than inlined in ``pipeline.py`` so
it has one job and is trivially unit-testable on its own.
"""

from __future__ import annotations

from dataclasses import dataclass

from llm.provider import LLMResponse


@dataclass
class ValidationResult:
    """Outcome of validating an ``LLMResponse``."""

    valid: bool
    issue: str | None = None
    """``"empty"`` or ``"truncated"`` when ``valid`` is False, else ``None``."""


def validate_response(response: LLMResponse) -> ValidationResult:
    """Check an ``LLMResponse`` for the failure modes Task B5 requires handling.

    Args:
        response: The provider's response to validate.

    Returns:
        A ``ValidationResult`` -- ``valid=True`` if the response is usable,
        otherwise ``valid=False`` with ``issue`` set to explain why.
    """
    if response.is_empty:
        return ValidationResult(valid=False, issue="empty")
    if response.truncated:
        return ValidationResult(valid=False, issue="truncated")
    return ValidationResult(valid=True)
