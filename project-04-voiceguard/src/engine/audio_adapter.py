"""Optional audio transcription adapter and ASR quality gate.

IMPORTANT: Transcript-auditing throughput does NOT measure end-to-end audio
transcription (ASR) throughput. This adapter separates ASR quality checks
from transcript compliance auditing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from src.domain.models import CallRecord, Severity, ViolationCategory, ViolationFinding


@dataclass(frozen=True)
class AudioQualityAssessment:
    asr_available: bool
    asr_confidence: float | None
    findings: list[ViolationFinding]


class AudioTranscriptionAdapter(Protocol):
    def check_audio_evidence(self, call: CallRecord) -> AudioQualityAssessment:
        ...


class MetadataAudioAdapter:
    """Checks ASR metadata confidence when present; low ASR confidence escalates to REVIEW."""

    def __init__(self, min_asr_confidence: float = 0.55) -> None:
        self.min_asr_confidence = min_asr_confidence

    def check_audio_evidence(self, call: CallRecord) -> AudioQualityAssessment:
        conf = call.metadata.asr_confidence
        if conf is None:
            return AudioQualityAssessment(asr_available=False, asr_confidence=None, findings=[])
        if conf < self.min_asr_confidence:
            finding = ViolationFinding(
                rule_id="AUD-ASR-001",
                agent_name="MetadataAudioAdapter",
                category=ViolationCategory.MISSING_EVIDENCE,
                severity=Severity.HIGH,
                confidence=round(1.0 - conf, 4),
                evidence_location="metadata:asr_confidence",
                redacted_evidence=f"asr_confidence={conf:.2f} < {self.min_asr_confidence:.2f}",
                explanation="Low ASR transcription confidence; cannot certify PASS without human review.",
                is_deterministic=True,
            )
            return AudioQualityAssessment(asr_available=True, asr_confidence=conf, findings=[finding])
        return AudioQualityAssessment(asr_available=True, asr_confidence=conf, findings=[])
