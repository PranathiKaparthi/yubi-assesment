"""Optional bounded LLM adapter interface (disabled by default; no external API required)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from src.domain.models import CallRecord, Severity, ViolationCategory, ViolationFinding


class LLMReviewSchema(BaseModel):
    """Strict schema enforced on any optional external LLM response."""

    flagged: bool
    category: ViolationCategory | None = None
    severity: Severity = Severity.MEDIUM
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    rationale: str = Field(default="", max_length=500)


@dataclass(frozen=True)
class LLMAdapterResult:
    enabled: bool
    findings: list[ViolationFinding]
    estimated_cost_usd: float = 0.0
    error: str | None = None


class OptionalLLMAdapter(Protocol):
    def analyze(self, call: CallRecord) -> LLMAdapterResult:
        ...


class DisabledLocalLLMAdapter:
    """Default zero-cost local adapter when external LLM integration is disabled."""

    def analyze(self, call: CallRecord) -> LLMAdapterResult:
        return LLMAdapterResult(enabled=False, findings=[], estimated_cost_usd=0.0, error=None)


def validate_llm_json_response(raw_json: str) -> LLMReviewSchema:
    """Validate untrusted LLM output against strict schema; fail closed on malformed output."""
    try:
        return LLMReviewSchema.model_validate_json(raw_json)
    except ValidationError as exc:
        raise ValueError(f"LLM structured output validation failed: {exc}") from exc
