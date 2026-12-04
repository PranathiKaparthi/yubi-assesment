"""Unit tests for metrics engine, main evaluation runner, LLM validator, and dataset quality inspector."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.config import Settings
from src.domain.models import AuditResult, Decision, InvariantCheckResult, ProcessingStatus, ViolationCategory
from src.engine.llm_adapter import DisabledLocalLLMAdapter, validate_llm_json_response
from src.main import run_sample_evaluation
from src.metrics.collector import compute_classification_metrics, compute_operational_metrics
from src.validators.input_validator import inspect_dataset_quality, parse_json_or_jsonl_stream


def test_metrics_undefined_denominators_return_none() -> None:
    res = [
        AuditResult(
            call_id="M1",
            policy_version="v1.0.0",
            policy_checksum="x",
            decision=Decision.PASS,
            processing_status=ProcessingStatus.COMPLETED,
            explanation="ok",
            confidence=0.95,
            invariant_checks=[InvariantCheckResult(invariant_id="I1", passed=True, message="ok")],
        )
    ]
    gt = {"M1": {"expected_decision": "PASS", "expected_categories": [], "is_critical": False}}
    cm = compute_classification_metrics(res, gt)
    # Zero TP+FP and zero TP+FN -> precision/recall undefined (None), never fabricated as 1.0 or 0.0
    assert cm["binary_strict_with_abstentions"]["precision"] is None
    assert cm["binary_strict_with_abstentions"]["recall"] is None

    op = compute_operational_metrics([], elapsed_seconds=0.0, total_attempted=0, unique_received=0)
    assert op["audit_completeness_pct"] is None
    assert op["latency_p50_ms"] is None


def test_metrics_abstentions_not_counted_as_pass() -> None:
    res = [
        AuditResult(
            call_id="M2",
            policy_version="v1.0.0",
            policy_checksum="x",
            decision=Decision.REVIEW,
            processing_status=ProcessingStatus.COMPLETED,
            violation_categories=[ViolationCategory.MISSING_EVIDENCE],
            explanation="review",
            confidence=0.5,
        )
    ]
    gt = {"M2": {"expected_decision": "VIOLATION", "expected_categories": ["MISSING_CONSENT"], "is_critical": True}}
    cm = compute_classification_metrics(res, gt)
    assert cm["abstention_review_count"] == 1
    assert cm["binary_strict_with_abstentions"]["fn"] == 1
    assert cm["critical_violation_recall"] == 0.0


def test_dataset_quality_and_streaming_parser() -> None:
    raw = [
        {"call_id": "OK-1", "utterances": [{"speaker": "AGENT", "text": "hello"}]},
        {"call_id": "OK-1", "utterances": [{"speaker": "AGENT", "text": "hello"}]},
        {"call_id": "BAD-1", "utterances": []},
        {"call_id": "BAD-2", "utterances": [{"speaker": "UNKNOWN", "text": "hi"}]},
        "not-a-dict",
    ]
    dq = inspect_dataset_quality(raw)
    assert dq.total_records == 5
    assert dq.duplicate_call_ids == 1
    assert dq.empty_transcripts == 1
    assert dq.invalid_speaker_roles == 1
    assert dq.malformed_records == 1

    jsonl = '{"call_id":"J1","utterances":[{"speaker":"AGENT","text":"hi"}]}\n{bad_json}\n'
    parsed = list(parse_json_or_jsonl_stream(jsonl))
    assert len(parsed) == 2
    assert "__malformed_line__" in parsed[1]


def test_llm_schema_validator_fails_closed() -> None:
    adapter = DisabledLocalLLMAdapter()
    assert adapter is not None
    parsed = validate_llm_json_response('{"flagged": true, "category": "UNAUTHORIZED_PROMISE", "severity": "HIGH", "confidence": 0.9, "rationale": "test"}')
    assert parsed.flagged is True
    with pytest.raises(ValueError):
        validate_llm_json_response("not json")


def test_run_sample_evaluation_and_api_batch(tmp_path: Path) -> None:
    cfg = Settings(db_path=tmp_path / "sample_eval.db")
    payload = run_sample_evaluation(cfg)
    assert payload["operational_metrics"]["invariant_violations"] == 0
    assert payload["operational_metrics"]["duplicate_final_audit_records"] == 0
    assert payload["classification_metrics"]["critical_violation_recall"] == 1.0
    assert payload["classification_metrics"]["binary_strict_with_abstentions"]["f1"] >= 0.95

    client = TestClient(app)
    csv_bytes = (
        b"call_id,turn_index,speaker,timestamp_sec,text\n"
        b"BATCH-CSV-1,0,AGENT,0.0,This call is being recorded. Do you consent to proceed?\n"
        b"BATCH-CSV-1,1,CUSTOMER,3.0,Yes I consent.\n"
    )
    r = client.post("/audit/batch", files={"file": ("calls.csv", csv_bytes, "text/csv")})
    assert r.status_code == 200
    assert r.json()["processed"] == 1
    assert client.get("/calls").status_code == 200
    assert client.get("/metrics").status_code == 200
