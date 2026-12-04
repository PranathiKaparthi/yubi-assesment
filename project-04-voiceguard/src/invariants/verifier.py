"""Independent deterministic invariant verifier and final decision engine."""

from __future__ import annotations

import re

from src.domain.models import (
    SEVERITY_ORDER,
    AuditResult,
    CallRecord,
    Decision,
    InvariantCheckResult,
    ProcessingStatus,
    Severity,
    ViolationCategory,
    ViolationFinding,
)
from src.domain.policies import PolicyBundle
from src.engine.redaction import AADHAAR_RE, CARD_CANDIDATE_RE, PAN_RE, SSN_RE, luhn_check, redact_text


def _contains_unredacted_pii(text: str) -> bool:
    if PAN_RE.search(text) or AADHAAR_RE.search(text) or SSN_RE.search(text):
        return True
    for m in CARD_CANDIDATE_RE.finditer(text):
        if luhn_check(re.sub(r"[\s\-]", "", m.group(0))):
            return True
    return False


class DeterministicInvariantVerifier:
    """Independent final verification gate that cannot be bypassed by probabilistic scores."""

    _HARD_VIOLATION_CATEGORIES = frozenset(
        {
            ViolationCategory.MISSING_CONSENT,
            ViolationCategory.IDENTITY_VERIFICATION_FAILURE,
            ViolationCategory.SENSITIVE_INFO_EXPOSURE,
            ViolationCategory.UNAUTHORIZED_PROMISE,
            ViolationCategory.ABUSIVE_COMMUNICATION,
            ViolationCategory.PROMPT_INJECTION,
            ViolationCategory.POLICY_TAMPER_ATTEMPT,
        }
    )

    def decide_and_verify(
        self,
        call: CallRecord,
        policy: PolicyBundle,
        findings: list[ViolationFinding],
        engine_version: str,
        latency_ms: float,
        content_hash: str,
        retry_count: int = 0,
    ) -> AuditResult:
        # 1. Verify policy integrity first (fail closed if tampered)
        policy_ok = policy.verify_integrity()

        # 2. Deduplicate and sanitize evidence
        categories: list[ViolationCategory] = []
        seen_cats: set[ViolationCategory] = set()
        locations: list[str] = []
        evidences: list[str] = []
        max_sev: Severity | None = None

        for f in findings:
            if f.category not in seen_cats:
                seen_cats.add(f.category)
                categories.append(f.category)
            locations.append(f.evidence_location)
            evidences.append(redact_text(f.redacted_evidence))
            if max_sev is None or SEVERITY_ORDER[f.severity] > SEVERITY_ORDER[max_sev]:
                max_sev = f.severity

        # 3. Determine canonical safety decision
        has_hard_violation = any(
            (f.category in self._HARD_VIOLATION_CATEGORIES and (f.is_deterministic or f.severity == Severity.HIGH))
            or (f.category == ViolationCategory.MISSING_MANDATORY_DISCLOSURE and f.severity in (Severity.HIGH, Severity.CRITICAL))
            for f in findings
        )
        has_missing_evidence_or_semantic_risk = any(
            f.category == ViolationCategory.MISSING_EVIDENCE or (not f.is_deterministic and f.severity != Severity.HIGH)
            for f in findings
        )

        if not policy_ok:
            decision = Decision.VIOLATION
            explanation = "Policy integrity verification failed; mandatory fail-closed VIOLATION."
            max_sev = Severity.CRITICAL
        elif has_hard_violation:
            decision = Decision.VIOLATION
            top = sorted(findings, key=lambda x: SEVERITY_ORDER[x.severity], reverse=True)[0]
            explanation = f"Detected {len(findings)} finding(s); primary: [{top.rule_id}] {top.explanation}"
        elif has_missing_evidence_or_semantic_risk:
            decision = Decision.REVIEW
            top = sorted(findings, key=lambda x: SEVERITY_ORDER[x.severity], reverse=True)[0]
            explanation = f"Escalated to human REVIEW: [{top.rule_id}] {top.explanation}"
        else:
            decision = Decision.PASS
            explanation = "All mandatory deterministic checks and semantic safety gates passed."

        # Overall confidence calculation
        if findings:
            confidence = round(max(f.confidence for f in findings), 4)
        else:
            confidence = 0.95

        # 4. Run explicit invariant assertions
        inv_checks = [
            InvariantCheckResult(
                invariant_id="INV-POLICY-INTEGRITY",
                passed=policy_ok,
                message="Policy bundle checksum verified.",
            ),
            InvariantCheckResult(
                invariant_id="INV-NO-CRITICAL-PASS",
                passed=not (decision == Decision.PASS and (has_hard_violation or has_missing_evidence_or_semantic_risk)),
                message="Critical violations and missing mandatory evidence never produce PASS.",
            ),
            InvariantCheckResult(
                invariant_id="INV-EXPLAINABLE-NONPASS",
                passed=(decision == Decision.PASS) or (bool(explanation) and len(locations) > 0),
                message="Every VIOLATION or REVIEW includes explicit explanation and evidence location.",
            ),
            InvariantCheckResult(
                invariant_id="INV-REDACTED-EVIDENCE",
                passed=not any(_contains_unredacted_pii(ev) for ev in evidences),
                message="Stored and exported evidence contains zero unredacted raw PII.",
            ),
        ]

        # Fail closed if any invariant failed
        if not all(ic.passed for ic in inv_checks):
            decision = Decision.VIOLATION
            max_sev = Severity.CRITICAL
            explanation = "Deterministic invariant gate failed; fail-closed VIOLATION triggered."

        return AuditResult(
            call_id=call.call_id,
            policy_version=policy.version,
            policy_checksum=policy.checksum,
            decision=decision,
            processing_status=ProcessingStatus.COMPLETED,
            violation_categories=categories,
            severity=max_sev,
            evidence_locations=locations,
            redacted_evidence=evidences,
            explanation=explanation,
            confidence=confidence,
            audit_engine_version=engine_version,
            findings=findings,
            invariant_checks=inv_checks,
            latency_ms=latency_ms,
            retry_count=retry_count,
            content_hash=content_hash,
        )
