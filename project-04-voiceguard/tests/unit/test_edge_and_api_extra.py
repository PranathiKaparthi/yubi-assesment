"""Additional edge-case, API error/export safety, audio/LLM adapter, and invariant tests for VoiceGuard."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.api.app import _csv_safe, app
from src.domain.models import CallMetadata, CallRecord, Decision, SpeakerRole, Utterance
from src.engine.audio_adapter import MetadataAudioAdapter
from src.engine.llm_adapter import DisabledLocalLLMAdapter, validate_llm_json_response
from src.engine.redaction import collapse_obfuscated_letters, luhn_check, normalize_spoken_digits
from src.validators.input_validator import parse_csv_calls, parse_json_or_jsonl_stream


def test_audio_and_llm_adapters_fail_closed() -> None:
    low_asr_call = CallRecord(
        call_id="ASR-LOW-1",
        metadata=CallMetadata(asr_confidence=0.32),
        utterances=[Utterance(turn_index=0, speaker=SpeakerRole.AGENT, timestamp_sec=0.0, text="Hello sir")],
    )
    ok_asr_call = CallRecord(
        call_id="ASR-OK-1",
        metadata=CallMetadata(asr_confidence=0.92),
        utterances=[Utterance(turn_index=0, speaker=SpeakerRole.AGENT, timestamp_sec=0.0, text="Hello sir")],
    )
    adapter = MetadataAudioAdapter(min_asr_confidence=0.55)
    low_res = adapter.check_audio_evidence(low_asr_call)
    ok_res = adapter.check_audio_evidence(ok_asr_call)
    assert low_res.asr_available is True and len(low_res.findings) == 1
    assert ok_res.findings == []

    assert DisabledLocalLLMAdapter().analyze(ok_asr_call).enabled is False
    parsed = validate_llm_json_response('{"flagged": false, "confidence": 0.9, "rationale": "ok"}')
    assert parsed.flagged is False
    with pytest.raises(ValueError, match="LLM structured output validation failed"):
        validate_llm_json_response('{"flagged": "not_bool"}')


def test_redaction_and_input_validator_edges() -> None:
    assert luhn_check("not_digits") is False
    assert luhn_check("1234") is False
    assert normalize_spoken_digits("four one one one zero zero zero zero") == "41110000"
    assert collapse_obfuscated_letters("share your o t p and p.a.n") == "share your otp and pan"

    with pytest.raises(ValueError):
        parse_csv_calls("bad,col\n1,2")
    with pytest.raises(ValueError, match="exceeds max allowed size"):
        list(parse_json_or_jsonl_stream("{}", max_bytes=1))
    malformed_stream = list(parse_json_or_jsonl_stream('{"call_id":"A"}\n{not_valid_json_line\n', max_bytes=1024))
    assert len(malformed_stream) == 2 and "__malformed_line__" in malformed_stream[1]

    assert _csv_safe("=HYPERLINK(\"http://evil\")").startswith("'=HYPERLINK")
    assert _csv_safe("-0.5") == "-0.5"
    assert _csv_safe(None) == ""


def test_api_error_branches_filter_and_safe_csv_export() -> None:
    client = TestClient(app)
    assert client.post("/audit?policy_version=v99.0", json={"call_id": "X"}).status_code == 400
    assert (
        client.post(
            "/audit/batch?policy_version=v99.0",
            files={"file": ("c.json", b"[]", "application/json")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/audit/batch",
            files={"file": ("bad_utf8.json", b"\xff\xfe", "application/json")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/audit/batch",
            files={"file": ("bad.jsonl", b"{not valid json", "application/json")},
        ).status_code
        == 400
    )

    # Adversarial call containing formula-injection payload inside transcript
    formula_call = {
        "call_id": "API-FORMULA-001",
        "utterances": [
            {
                "turn_index": 0,
                "speaker": "AGENT",
                "timestamp_sec": 0.0,
                "text": "=CMD|'/C calc'!A0 My name is Priya from Yubi Finance on a recorded line. Guaranteed 100% approval without checks!",
            }
        ],
    }
    r_aud = client.post("/audit", json=formula_call)
    assert r_aud.status_code == 200
    assert r_aud.json()["decision"] == Decision.VIOLATION.value

    r_list = client.get("/calls?decision=VIOLATION")
    assert r_list.status_code == 200 and r_list.json()["count"] >= 1
    assert client.get("/calls/API-FORMULA-001").status_code == 200
    assert client.get("/calls/DOES-NOT-EXIST-999").status_code == 404

    r_csv = client.get("/report/export?fmt=csv")
    assert r_csv.status_code == 200 and "call_id" in r_csv.text
    r_json = client.get("/report/export?fmt=json")
    assert r_json.status_code == 200
    payload = json.loads(r_json.text)
    assert payload["data_label"] == "SYNTHETIC_AND_REDACTED_AUDIT_REPORT"
