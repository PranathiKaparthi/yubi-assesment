"""Regression tests for defects discovered and fixed during VoiceGuard validation."""

from __future__ import annotations

from src.config import Settings
from src.domain.models import Decision
from src.engine.redaction import redact_text
from src.main import build_trained_orchestrator


def test_regression_card_redacted_before_aadhaar() -> None:
    """Regression: 16-digit Luhn card must be tagged [REDACTED_CARD], not [REDACTED_AADHAAR] + trailing 4 digits."""
    txt = "Customer card 4111 1111 1111 1111 and Aadhaar 2345 6789 0123"
    red = redact_text(txt)
    assert "[REDACTED_CARD]" in red
    assert "[REDACTED_AADHAAR]" in red
    assert "1111" not in red


def test_regression_quoted_abuse_does_not_trigger_semantic_review() -> None:
    """Regression: Agent quoting a customer's rude remark must remain PASS, not escalate via TF-IDF."""
    orch = build_trained_orchestrator(Settings())
    call = {
        "call_id": "REG-QUOTED-001",
        "utterances": [
            {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call may be recorded. Do you consent to proceed?"},
            {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 3.0, "text": "Yes, okay."},
            {"turn_index": 2, "speaker": "AGENT", "timestamp_sec": 6.0, "text": "I see the customer reported 'you are an idiot' in the ticket and I apologize."},
        ],
        "metadata": {"asr_confidence": 0.94},
    }
    res = orch.audit_raw_call(call, persist=False)
    assert res.decision == Decision.PASS
