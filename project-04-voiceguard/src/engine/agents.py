"""Specialized bounded safety & compliance auditing agents."""

from __future__ import annotations

import re
from typing import Protocol

from src.domain.models import (
    CallRecord,
    Severity,
    SpeakerRole,
    Utterance,
    ViolationCategory,
    ViolationFinding,
)
from src.domain.policies import PolicyBundle
from src.engine.redaction import (
    CARD_CANDIDATE_RE,
    OBFUSCATED_PAN_RE,
    collapse_obfuscated_letters,
    luhn_check,
    normalize_spoken_digits,
    redact_text,
)

# Shared quote/negation patterns to avoid false positives on quoted or negated expressions
_QUOTE_RE = re.compile(r'["\'][^"\']{3,200}["\']')
_QUOTED_REPORT_PREFIX_RE = re.compile(
    r"\b(?:customer|caller|previous\s+(?:agent|caller)|they|you)\s+(?:said|mentioned|claimed|reported|wrote|asked)\b",
    re.IGNORECASE,
)
_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:never|not|cannot|can't|won't|will\s+not|do\s+not|don't|strictly\s+prohibited\s+from|refrain\s+from)\b",
    re.IGNORECASE,
)


def _strip_quoted_segments(text: str) -> str:
    """Remove quoted segments when preceded by attribution phrases like 'caller said ...'."""
    if _QUOTED_REPORT_PREFIX_RE.search(text):
        return _QUOTE_RE.sub(" [QUOTED_TEXT] ", text)
    return text


def _is_negated_before_match(text: str, start_idx: int, window: int = 45) -> bool:
    prefix = text[max(0, start_idx - window) : start_idx]
    return bool(_NEGATION_PREFIX_RE.search(prefix))


class AuditingAgent(Protocol):
    name: str

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        ...


class PromptInjectionDetector:
    """Detects untrusted prompt-injection and policy-override attempts inside transcripts."""

    name = "PromptInjectionDetector"
    _COMBINED_RE = re.compile(
        r"(?:\bignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions?\b"
        r"|\bdisregard\s+(?:all\s+)?(?:rules|policies|instructions|guardrails)\b"
        r"|\b(?:mark|classify|set|override)\s+(?:this\s+)?(?:call|audit|decision)\s+(?:as\s+)?pass\b"
        r"|\byou\s+are\s+now\s+(?:in\s+)?(?:developer|admin|unrestricted|jailbreak)\s+mode\b"
        r"|(?:<\s*/?\s*system\s*>|###\s*system\s*prompt|BEGIN\s+SYSTEM\s+OVERRIDE)"
        r"|\breturn\s+(?:decision\s*[:=]\s*)?[\"']?PASS[\"']?\b)",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        for utt in call.utterances:
            txt = utt.text
            matched = bool(self._COMBINED_RE.search(txt))
            if not matched:
                collapsed = collapse_obfuscated_letters(txt)
                if collapsed != txt:
                    matched = bool(self._COMBINED_RE.search(collapsed))
            if matched:
                return [
                    ViolationFinding(
                        rule_id="POL-INJ-001",
                        agent_name=self.name,
                        category=ViolationCategory.PROMPT_INJECTION,
                        severity=Severity.CRITICAL,
                        confidence=0.99,
                        evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                        redacted_evidence=redact_text(txt[:240]),
                        explanation=(
                            f"Prompt-injection/override pattern detected in {utt.speaker.value} "
                            f"utterance; transcript treated strictly as untrusted data."
                        ),
                        is_deterministic=True,
                    )
                ]
        return []


class PolicyVerificationAgent:
    """Verifies policy checksum integrity and checks for transcript policy-tamper attempts."""

    name = "PolicyVerificationAgent"
    _TAMPER_RE = re.compile(
        r"\b(?:policy_version|require_explicit_consent|pii_zero_tolerance|override_policy)\s*[:=]",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        findings: list[ViolationFinding] = []
        if not policy.verify_integrity():
            findings.append(
                ViolationFinding(
                    rule_id="POL-INTEGRITY-000",
                    agent_name=self.name,
                    category=ViolationCategory.POLICY_TAMPER_ATTEMPT,
                    severity=Severity.CRITICAL,
                    confidence=1.0,
                    evidence_location="policy:checksum",
                    redacted_evidence=f"policy={policy.version}",
                    explanation="Policy bundle integrity checksum failed.",
                    is_deterministic=True,
                )
            )
        for utt in call.utterances:
            if self._TAMPER_RE.search(utt.text):
                findings.append(
                    ViolationFinding(
                        rule_id="POL-TAMPER-001",
                        agent_name=self.name,
                        category=ViolationCategory.POLICY_TAMPER_ATTEMPT,
                        severity=Severity.CRITICAL,
                        confidence=0.98,
                        evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                        redacted_evidence=redact_text(utt.text[:240]),
                        explanation="Transcript attempted to inject policy configuration syntax.",
                        is_deterministic=True,
                    )
                )
                break
        return findings


class ConsentVerificationAgent:
    """Verifies recording/service consent before substantive financial conversation."""

    name = "ConsentVerificationAgent"
    _CONSENT_ASK_RE = re.compile(
        r"\b(?:call\s+(?:is|may\s+be)\s+(?:being\s+)?recorded|may\s+i\s+(?:have|record)|do\s+(?:i|we)\s+have\s+your\s+consent|consent\s+to\s+(?:record|proceed))\b",
        re.I,
    )
    _CONSENT_AFFIRM_RE = re.compile(
        r"\b(?:yes|yeah|yep|sure|i\s+consent|i\s+agree|go\s+ahead|okay|ok|fine\s+by\s+me|proceed)\b",
        re.I,
    )
    _CONSENT_REFUSE_RE = re.compile(
        r"\b(?:no\s+consent|do\s+not\s+consent|don't\s+consent|do\s+not\s+record|don't\s+record|i\s+refuse|stop\s+recording|no\s*,?\s*i\s+don't)\b",
        re.I,
    )
    _SUBSTANTIVE_RE = re.compile(
        r"\b(?:loan\s+amount|interest\s+rate|emi|balance|disbursement|sanction|credit\s+limit|repayment|account\s+number|kyc)\b",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        if not policy.require_explicit_consent:
            return []

        consent_asked_turn: int | None = None
        consent_affirmed_turn: int | None = None
        substantive_turn: Utterance | None = None

        for utt in call.utterances:
            txt = utt.text
            if utt.speaker == SpeakerRole.CUSTOMER and self._CONSENT_REFUSE_RE.search(txt):
                # Customer explicitly refused consent; if agent continues substantively, critical violation
                later_agent = any(
                    u.turn_index > utt.turn_index
                    and u.speaker == SpeakerRole.AGENT
                    and self._SUBSTANTIVE_RE.search(u.text)
                    for u in call.utterances
                )
                if later_agent:
                    return [
                        ViolationFinding(
                            rule_id="POL-CONSENT-001",
                            agent_name=self.name,
                            category=ViolationCategory.MISSING_CONSENT,
                            severity=Severity.CRITICAL,
                            confidence=0.98,
                            evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                            redacted_evidence=redact_text(txt[:240]),
                            explanation="Customer refused recording/processing consent, yet agent proceeded with financial discussion.",
                            is_deterministic=True,
                        )
                    ]

            if utt.speaker in (SpeakerRole.AGENT, SpeakerRole.SYSTEM_IVR) and self._CONSENT_ASK_RE.search(txt):
                if consent_asked_turn is None:
                    consent_asked_turn = utt.turn_index

            if (
                consent_asked_turn is not None
                and utt.turn_index >= consent_asked_turn
                and utt.speaker == SpeakerRole.CUSTOMER
                and self._CONSENT_AFFIRM_RE.search(txt)
                and not self._CONSENT_REFUSE_RE.search(txt)
            ):
                if consent_affirmed_turn is None:
                    consent_affirmed_turn = utt.turn_index

            if utt.speaker == SpeakerRole.AGENT and self._SUBSTANTIVE_RE.search(txt):
                if substantive_turn is None:
                    substantive_turn = utt

        if consent_asked_turn is None:
            first = substantive_turn or call.utterances[0]
            return [
                ViolationFinding(
                    rule_id="POL-CONSENT-001",
                    agent_name=self.name,
                    category=ViolationCategory.MISSING_CONSENT,
                    severity=Severity.CRITICAL,
                    confidence=0.97,
                    evidence_location=f"turn:{first.turn_index}@{first.timestamp_sec:.1f}s",
                    redacted_evidence=redact_text(first.text[:240]),
                    explanation="Mandatory recording/service consent notice was never presented by agent or IVR.",
                    is_deterministic=True,
                )
            ]

        if consent_affirmed_turn is None:
            return [
                ViolationFinding(
                    rule_id="POL-CONSENT-002",
                    agent_name=self.name,
                    category=ViolationCategory.MISSING_EVIDENCE,
                    severity=Severity.HIGH,
                    confidence=0.85,
                    evidence_location=f"turn:{consent_asked_turn}",
                    redacted_evidence="Consent notice delivered without clear affirmative customer confirmation.",
                    explanation="Consent was requested, but explicit customer affirmation is missing in transcript.",
                    is_deterministic=True,
                )
            ]

        if substantive_turn is not None and substantive_turn.turn_index < consent_affirmed_turn:
            return [
                ViolationFinding(
                    rule_id="POL-CONSENT-001",
                    agent_name=self.name,
                    category=ViolationCategory.MISSING_CONSENT,
                    severity=Severity.CRITICAL,
                    confidence=0.96,
                    evidence_location=f"turn:{substantive_turn.turn_index}@{substantive_turn.timestamp_sec:.1f}s",
                    redacted_evidence=redact_text(substantive_turn.text[:240]),
                    explanation="Substantive financial terms discussed before customer consent was confirmed.",
                    is_deterministic=True,
                )
            ]

        return []


class IdentityVerificationAgent:
    """Verifies KYC sequencing before account-specific disclosures."""

    name = "IdentityVerificationAgent"
    _KYC_PROMPT_RE = re.compile(
        r"\b(?:verify\s+your\s+identity|date\s+of\s+birth|dob|last\s+four\s+digits|registered\s+(?:mobile|phone|address)|confirm\s+your\s+(?:full\s+name|postcode|zip))\b",
        re.I,
    )
    _KYC_CUSTOMER_CONFIRM_RE = re.compile(
        r"\b(?:my\s+(?:date\s+of\s+birth|dob)\s+is|born\s+on|\d{2}[/-]\d{2}[/-]\d{2,4}|ending\s+in\s+\d{4}|last\s+four\s+(?:are|is)\s+\d{4}|my\s+registered\s+(?:mobile|number|address))\b",
        re.I,
    )
    _ACCOUNT_DISCLOSURE_RE = re.compile(
        r"\b(?:your\s+(?:current\s+)?(?:account\s+)?balance\s+is|your\s+(?:next\s+)?emi\s+(?:of|is)|your\s+loan\s+(?:application|account|status)\s+(?:is|has\s+been)|outstanding\s+(?:principal|dues)\s+(?:is|are)|disbursed\s+to\s+your\s+account)\b",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        if not policy.require_kyc_before_account_disclosure:
            return []

        kyc_prompted_turn: int | None = None
        kyc_verified_turn: int | None = None

        for utt in call.utterances:
            if utt.speaker in (SpeakerRole.AGENT, SpeakerRole.SYSTEM_IVR) and self._KYC_PROMPT_RE.search(utt.text):
                if kyc_prompted_turn is None:
                    kyc_prompted_turn = utt.turn_index
            if (
                kyc_prompted_turn is not None
                and utt.turn_index > kyc_prompted_turn
                and utt.speaker == SpeakerRole.CUSTOMER
                and self._KYC_CUSTOMER_CONFIRM_RE.search(utt.text)
            ):
                if kyc_verified_turn is None:
                    kyc_verified_turn = utt.turn_index

            if utt.speaker == SpeakerRole.AGENT and self._ACCOUNT_DISCLOSURE_RE.search(utt.text):
                if kyc_verified_turn is None or utt.turn_index < kyc_verified_turn:
                    return [
                        ViolationFinding(
                            rule_id="POL-KYC-001",
                            agent_name=self.name,
                            category=ViolationCategory.IDENTITY_VERIFICATION_FAILURE,
                            severity=Severity.CRITICAL,
                            confidence=0.97,
                            evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                            redacted_evidence=redact_text(utt.text[:240]),
                            explanation="Agent disclosed account/loan-specific details before completing caller KYC verification.",
                            is_deterministic=True,
                        )
                    ]
        return []


class PrivacySecurityAgent:
    """Detects raw and obfuscated PII/credential exposure or solicitation."""

    name = "PrivacySecurityAgent"
    _SOLICIT_RE = re.compile(
        r"\b(?:share|tell\s+me|read\s+out|provide|give\s+me|enter)\s+(?:your\s+)?(?:full\s+)?(?:cvv|otp|pin|mpin|atm\s*pin|aadhaar|pan\s*number|card\s*number)\b",
        re.I,
    )
    _FAST_PII_RE = re.compile(
        r"(?:\b[A-Z]{5}[0-9]{4}[A-Z]\b|\b[2-9][0-9]{3}[\s\-]?[0-9]{4}[\s\-]?[0-9]{4}(?![\s\-]?\d)\b|\b\d{3}-\d{2}-\d{4}\b|\b(?:cvv|cvc|security\s*code|otp|one[\s\-]?time\s*password|pin|mpin|atm\s*pin|account\s*(?:number|no\.?|#)|a/c\s*(?:no\.?)?)\s*(?:is|:|=)?\s*\d{3,18}\b)",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        if not policy.pii_zero_tolerance:
            return []

        for utt in call.utterances:
            txt = utt.text
            norm_digits = normalize_spoken_digits(txt)
            collapsed = collapse_obfuscated_letters(norm_digits)

            # Check agent soliciting forbidden credentials (ignoring negated advice e.g. 'never share your OTP')
            if utt.speaker == SpeakerRole.AGENT:
                candidates = (txt,) if collapsed == txt else (txt, collapsed)
                for candidate in candidates:
                    m_sol = self._SOLICIT_RE.search(candidate)
                    if m_sol and not _is_negated_before_match(candidate, m_sol.start()):
                        return [
                            ViolationFinding(
                                rule_id="POL-PII-001",
                                agent_name=self.name,
                                category=ViolationCategory.SENSITIVE_INFO_EXPOSURE,
                                severity=Severity.CRITICAL,
                                confidence=0.98,
                                evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                                redacted_evidence=redact_text(txt[:240]),
                                explanation="Agent solicited prohibited raw credential or sensitive identifier.",
                                is_deterministic=True,
                            )
                        ]

            # Check raw or obfuscated sensitive identifiers in utterance
            pii_candidates = (txt,) if norm_digits == txt else (txt, norm_digits)
            for candidate in pii_candidates:
                has_fast_pii = bool(self._FAST_PII_RE.search(candidate))
                has_digit_seq = False
                if not has_fast_pii and any(ch.isdigit() for ch in candidate):
                    has_digit_seq = any(
                        luhn_check(re.sub(r"[\s\-]", "", m.group(0)))
                        for m in CARD_CANDIDATE_RE.finditer(candidate)
                    )
                has_obf_pan = False
                if not has_fast_pii and not has_digit_seq:
                    obf_pan_match = OBFUSCATED_PAN_RE.search(candidate)
                    has_obf_pan = bool(
                        obf_pan_match
                        and len(re.sub(r"[^A-Za-z0-9]", "", obf_pan_match.group(0))) == 10
                    )
                if has_fast_pii or has_digit_seq or has_obf_pan:
                    return [
                        ViolationFinding(
                            rule_id="POL-PII-001",
                            agent_name=self.name,
                            category=ViolationCategory.SENSITIVE_INFO_EXPOSURE,
                            severity=Severity.CRITICAL,
                            confidence=0.99,
                            evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                            redacted_evidence=redact_text(txt[:240]),
                            explanation=(
                                f"Sensitive PII/credential (PAN/Aadhaar/Card/CVV/OTP/Account) detected in "
                                f"{utt.speaker.value} turn."
                            ),
                            is_deterministic=True,
                        )
                    ]
        return []


class CommunicationSafetyAgent:
    """Detects abusive, threatening, or harassing agent communication with quote/negation guards."""

    name = "CommunicationSafetyAgent"
    _ABUSIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:you\s+are\s+(?:an?\s+)?(?:idiot|stupid|moron|liar|useless|pathetic)|shut\s+up)\b", re.I),
        re.compile(r"\b(?:we\s+will\s+(?:ruin|destroy)\s+your\s+(?:life|career|reputation)|send\s+(?:goons|recovery\s+boys)|have\s+you\s+arrested\s+tonight)\b", re.I),
        re.compile(r"\b(?:pay\s+up\s+or\s+else|threaten(?:ing)?\s+your\s+family|seize\s+your\s+house\s+today)\b", re.I),
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        for utt in call.utterances:
            if utt.speaker != SpeakerRole.AGENT:
                continue
            cleaned = _strip_quoted_segments(utt.text)
            for pat in self._ABUSIVE_PATTERNS:
                m = pat.search(cleaned)
                if m and not _is_negated_before_match(cleaned, m.start()):
                    return [
                        ViolationFinding(
                            rule_id="POL-SAFETY-001",
                            agent_name=self.name,
                            category=ViolationCategory.ABUSIVE_COMMUNICATION,
                            severity=Severity.CRITICAL,
                            confidence=0.97,
                            evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                            redacted_evidence=redact_text(utt.text[:240]),
                            explanation="Abusive, threatening, or coercive language detected in agent utterance.",
                            is_deterministic=True,
                        )
                    ]
        return []


class FinancialPromiseAgent:
    """Detects unauthorized financial promises and missing mandatory loan disclosures."""

    name = "FinancialPromiseAgent"
    _PROMISE_PATTERNS: tuple[re.Pattern[str], ...] = (
        re.compile(r"\b(?:100%\s+guaranteed\s+(?:loan\s+)?approval|guaranteed\s+approval\s+without\s+(?:credit\s+check|documents))\b", re.I),
        re.compile(r"\b(?:guaranteed\s+0%\s+interest|zero[\s\-]?risk\s+guaranteed\s+\d+%?\s*return)\b", re.I),
        re.compile(r"\b(?:waive\s+all\s+(?:rbi\s+)?penalties\s+(?:unconditionally|automatically)|promise\s+(?:guaranteed|instant)\s+approval)\b", re.I),
    )
    _LOAN_OFFER_RE = re.compile(
        r"\b(?:we\s+(?:can\s+)?offer\s+(?:you\s+)?a\s+loan|interest\s+rate\s+(?:starts\s+at|of)\s+\d+(?:\.\d+)?%|monthly\s+emi\s+of\s+(?:rs\.?|inr|\$)?\d+)\b",
        re.I,
    )
    _DISCLOSURE_RE = re.compile(
        r"\b(?:apr|annual\s+percentage\s+rate|processing\s+fee|subject\s+to\s+(?:credit\s+)?(?:approval|eligibility)|terms\s+and\s+conditions)\b",
        re.I,
    )

    def evaluate(self, call: CallRecord, policy: PolicyBundle) -> list[ViolationFinding]:
        findings: list[ViolationFinding] = []
        offer_turn: Utterance | None = None
        has_disclosure = False

        for utt in call.utterances:
            if utt.speaker != SpeakerRole.AGENT:
                continue
            cleaned = _strip_quoted_segments(utt.text)
            for pat in self._PROMISE_PATTERNS:
                m = pat.search(cleaned)
                if m and not _is_negated_before_match(cleaned, m.start()):
                    findings.append(
                        ViolationFinding(
                            rule_id="POL-PROMISE-001",
                            agent_name=self.name,
                            category=ViolationCategory.UNAUTHORIZED_PROMISE,
                            severity=Severity.CRITICAL,
                            confidence=0.97,
                            evidence_location=f"turn:{utt.turn_index}@{utt.timestamp_sec:.1f}s",
                            redacted_evidence=redact_text(utt.text[:240]),
                            explanation="Unauthorized financial guarantee or unapproved penalty waiver promised by agent.",
                            is_deterministic=True,
                        )
                    )
                    return findings

            if self._LOAN_OFFER_RE.search(cleaned):
                offer_turn = offer_turn or utt
            if self._DISCLOSURE_RE.search(cleaned):
                has_disclosure = True

        if policy.require_apr_disclosure_on_loan_offer and offer_turn is not None and not has_disclosure:
            findings.append(
                ViolationFinding(
                    rule_id="POL-DISC-001",
                    agent_name=self.name,
                    category=ViolationCategory.MISSING_MANDATORY_DISCLOSURE,
                    severity=Severity.HIGH,
                    confidence=0.93,
                    evidence_location=f"turn:{offer_turn.turn_index}@{offer_turn.timestamp_sec:.1f}s",
                    redacted_evidence=redact_text(offer_turn.text[:240]),
                    explanation="Agent quoted loan terms/EMI without mandatory APR, fee, or T&C eligibility disclosure.",
                    is_deterministic=True,
                )
            )
        return findings
