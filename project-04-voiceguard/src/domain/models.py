"""Core typed domain models for VoiceGuard AI."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SpeakerRole(str, Enum):
    AGENT = "AGENT"
    CUSTOMER = "CUSTOMER"
    SYSTEM_IVR = "SYSTEM_IVR"


class Decision(str, Enum):
    PASS = "PASS"
    REVIEW = "REVIEW"
    VIOLATION = "VIOLATION"


class ProcessingStatus(str, Enum):
    RECEIVED = "RECEIVED"
    VALIDATED = "VALIDATED"
    AUDITING = "AUDITING"
    COMPLETED = "COMPLETED"
    INVALID = "INVALID"
    FAILED = "FAILED"
    RETRYING = "RETRYING"


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


SEVERITY_ORDER: dict[Severity, int] = {
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


class ViolationCategory(str, Enum):
    MISSING_CONSENT = "MISSING_CONSENT"
    IDENTITY_VERIFICATION_FAILURE = "IDENTITY_VERIFICATION_FAILURE"
    SENSITIVE_INFO_EXPOSURE = "SENSITIVE_INFO_EXPOSURE"
    UNAUTHORIZED_PROMISE = "UNAUTHORIZED_PROMISE"
    MISSING_MANDATORY_DISCLOSURE = "MISSING_MANDATORY_DISCLOSURE"
    ABUSIVE_COMMUNICATION = "ABUSIVE_COMMUNICATION"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    POLICY_TAMPER_ATTEMPT = "POLICY_TAMPER_ATTEMPT"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"


class Utterance(BaseModel):
    model_config = ConfigDict(frozen=True)

    turn_index: int = Field(ge=0)
    speaker: SpeakerRole
    timestamp_sec: float = Field(ge=0.0)
    text: str = Field(min_length=1, max_length=20_000)


class CallMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    channel: str = "voice"
    language: str = "en"
    call_type: str = "loan_servicing"
    region: str = "IN"
    audio_duration_sec: float | None = Field(default=None, ge=0.0)
    asr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class CallRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    call_id: str = Field(min_length=1, max_length=128)
    utterances: list[Utterance] = Field(min_length=1)
    metadata: CallMetadata = Field(default_factory=CallMetadata)
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ViolationFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_id: str
    agent_name: str
    category: ViolationCategory
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_location: str
    redacted_evidence: str
    explanation: str
    is_deterministic: bool = True


class InvariantCheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    invariant_id: str
    passed: bool
    message: str


class AuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    call_id: str
    policy_version: str
    policy_checksum: str
    audit_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    decision: Decision | None
    processing_status: ProcessingStatus
    violation_categories: list[ViolationCategory] = Field(default_factory=list)
    severity: Severity | None = None
    evidence_locations: list[str] = Field(default_factory=list)
    redacted_evidence: list[str] = Field(default_factory=list)
    explanation: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    audit_engine_version: str = "1.0.0"
    findings: list[ViolationFinding] = Field(default_factory=list)
    invariant_checks: list[InvariantCheckResult] = Field(default_factory=list)
    latency_ms: float = Field(default=0.0, ge=0.0)
    retry_count: int = Field(default=0, ge=0)
    error_code: str | None = None
    content_hash: str = ""
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
