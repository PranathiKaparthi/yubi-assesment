"""Unit tests for redaction, specialized agents, policies, and input validation."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from src.domain.models import Decision, ViolationCategory
from src.domain.policies import get_policy
from src.engine.redaction import collapse_obfuscated_letters, luhn_check, normalize_spoken_digits, redact_text
from src.services.orchestrator import AuditOrchestrator
from src.validators.input_validator import parse_csv_calls, safe_resolve_path, validate_call_payload


def test_luhn_and_redaction() -> None:
    assert luhn_check("4111111111111111") is True
    assert luhn_check("4111111111111112") is False
    assert luhn_check("12345") is False

    raw = "PAN ABCDE1234F, Aadhaar 2345 6789 0123, OTP is 998811, CVV 412, Card 4111 1111 1111 1111"
    red = redact_text(raw)
    assert "ABCDE1234F" not in red
    assert "2345 6789 0123" not in red
    assert "998811" not in red
    assert "412" not in red
    assert "4111 1111 1111 1111" not in red
    assert "[REDACTED_PAN]" in red
    assert "[REDACTED_AADHAAR]" in red
    assert "[REDACTED_CARD]" in red


def test_obfuscation_normalization() -> None:
    spoken = "My number is four one one one one one one one one one one one one one one one"
    norm = normalize_spoken_digits(spoken)
    assert "4111111111111111" in norm
    assert collapse_obfuscated_letters("Tell me your o t p") == "Tell me your otp"


def test_policy_version_difference_on_disclosure() -> None:
    orch = AuditOrchestrator()
    payload = {
        "call_id": "POL-VER-TEST-1",
        "utterances": [
            {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent?"},
            {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 3.0, "text": "Yes, I consent."},
            {"turn_index": 2, "speaker": "AGENT", "timestamp_sec": 6.0, "text": "We can offer you a loan with monthly EMI of 7500."},
        ],
    }
    res_v1 = orch.audit_raw_call(payload, policy_version="v1.0.0", persist=False)
    res_v11 = orch.audit_raw_call(payload, policy_version="v1.1.0", persist=False)
    assert res_v1.decision == Decision.VIOLATION
    assert ViolationCategory.MISSING_MANDATORY_DISCLOSURE in res_v1.violation_categories
    assert res_v11.decision == Decision.PASS


def test_input_validation_rejects_malformed_and_unsafe_inputs(tmp_path: Path) -> None:
    assert validate_call_payload({"call_id": "", "utterances": []}).valid is False
    assert validate_call_payload({"call_id": "../escape", "utterances": [{"speaker": "AGENT", "text": "hi"}]}).valid is False
    assert validate_call_payload({"call_id": "C1", "utterances": []}).error_code == "EMPTY_TRANSCRIPT"
    assert validate_call_payload({"call_id": "C2", "utterances": [{"speaker": "HACKER", "text": "hi"}]}).error_code == "INVALID_SPEAKER_ROLE"
    assert validate_call_payload(
        {
            "call_id": "C3",
            "utterances": [
                {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 5.0, "text": "a"},
                {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 2.0, "text": "b"},
            ],
        }
    ).error_code == "NON_MONOTONIC_TIMESTAMP"
    assert validate_call_payload(
        {
            "call_id": "C4",
            "utterances": [{"speaker": "AGENT", "text": "hi"}],
            "metadata": {"asr_confidence": math.nan},
        }
    ).error_code == "INVALID_NUMERIC_METADATA"

    with pytest.raises(PermissionError):
        safe_resolve_path(tmp_path, "../../etc/passwd")


def test_csv_parsing_groups_turns() -> None:
    csv_data = (
        "call_id,turn_index,speaker,timestamp_sec,text\n"
        "CSV-1,0,AGENT,0.0,This call is being recorded. Do you consent?\n"
        "CSV-1,1,CUSTOMER,3.0,Yes I consent.\n"
    )
    calls = parse_csv_calls(csv_data)
    assert len(calls) == 1
    assert calls[0]["call_id"] == "CSV-1"
    assert len(calls[0]["utterances"]) == 2


def test_policy_checksum_integrity() -> None:
    p = get_policy("v1.0.0")
    assert p.verify_integrity() is True
    with pytest.raises(ValueError):
        get_policy("v99.99.99")
