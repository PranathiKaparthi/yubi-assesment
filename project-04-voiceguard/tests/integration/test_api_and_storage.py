"""Integration tests for FastAPI endpoints, SQLite persistence, retries, and crash recovery."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import app
from src.config import Settings
from src.domain.models import Decision, ProcessingStatus
from src.services.orchestrator import AuditOrchestrator
from src.services.storage import AuditStorage


def test_retry_recovery_and_terminal_failure(tmp_path: Path) -> None:
    db = tmp_path / "retry_test.db"
    cfg = Settings(db_path=db, max_retries=2)
    store = AuditStorage(db)
    orch = AuditOrchestrator(settings=cfg, storage=store)

    payload = {
        "call_id": "RETRY-CALL-1",
        "utterances": [
            {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent?"},
            {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 3.0, "text": "Yes, I consent."},
        ],
    }
    # Succeeds after 2 transient failures (within max_retries=2)
    res_ok = orch.audit_raw_call(payload, persist=True, simulate_transient_failures=2)
    assert res_ok.processing_status == ProcessingStatus.COMPLETED
    assert res_ok.retry_count == 2
    assert res_ok.decision == Decision.PASS

    # Fails terminally after 3 transient failures (> max_retries=2) and escalates safely to REVIEW
    payload2 = dict(payload, call_id="RETRY-CALL-2")
    res_fail = orch.audit_raw_call(payload2, persist=True, simulate_transient_failures=3)
    assert res_fail.processing_status == ProcessingStatus.FAILED
    assert res_fail.decision == Decision.REVIEW


def test_worker_crash_recovery_without_silent_loss(tmp_path: Path) -> None:
    db = tmp_path / "crash_recovery.db"
    store = AuditStorage(db)
    store.mark_state(
        call_id="CRASHED-CALL-1",
        policy_version="v1.0.0",
        audit_engine_version="1.0.0",
        policy_checksum="abc",
        content_hash="def",
        status=ProcessingStatus.AUDITING,
    )
    recovered = store.recover_interrupted_records(max_retries=1)
    assert len(recovered) == 1
    existing = store.get_existing("CRASHED-CALL-1", "v1.0.0", "1.0.0")
    assert existing is not None
    assert existing.processing_status == ProcessingStatus.RETRYING
    assert existing.retry_count == 1

    # Second interruption exceeds max_retries=1 -> terminal FAILED + REVIEW
    store.recover_interrupted_records(max_retries=1)
    existing2 = store.get_existing("CRASHED-CALL-1", "v1.0.0", "1.0.0")
    assert existing2 is not None
    assert existing2.processing_status == ProcessingStatus.FAILED
    assert existing2.decision == Decision.REVIEW


def test_fastapi_endpoints() -> None:
    client = TestClient(app)
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_pol = client.get("/policies")
    assert r_pol.status_code == 200
    assert len(r_pol.json()["policies"]) >= 2

    payload = {
        "call_id": "API-INT-001",
        "utterances": [
            {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent?"},
            {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 3.0, "text": "Yes, I consent."},
            {"turn_index": 2, "speaker": "AGENT", "timestamp_sec": 6.0, "text": "Your PAN is ABCDE1234F."},
        ],
    }
    r_audit = client.post("/audit", json=payload)
    assert r_audit.status_code == 200
    body = r_audit.json()
    assert body["decision"] == "VIOLATION"
    assert "ABCDE1234F" not in str(body["redacted_evidence"])

    # Export CSV does not leak raw PAN
    r_csv = client.get("/report/export?fmt=csv")
    assert r_csv.status_code == 200
    assert "ABCDE1234F" not in r_csv.text
