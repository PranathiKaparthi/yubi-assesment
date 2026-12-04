"""Deterministic system invariant tests across state transitions and edge cases."""

from __future__ import annotations

import json
from pathlib import Path

from src.config import Settings
from src.domain.models import Decision, ProcessingStatus
from src.engine.redaction import AADHAAR_RE, PAN_RE
from src.main import build_trained_orchestrator
from src.services.storage import AuditStorage


def test_independent_fixtures_invariants(tmp_path: Path) -> None:
    base_dir = Path(__file__).resolve().parent.parent.parent
    fixtures = json.loads((base_dir / "data" / "evaluation" / "independent_fixtures.json").read_text(encoding="utf-8"))
    cfg = Settings(db_path=tmp_path / "inv.db")
    store = AuditStorage(cfg.db_path)
    orch = build_trained_orchestrator(cfg, storage=store)

    results = orch.audit_batch_optimized(fixtures, persist=True)
    assert len(results) == len(fixtures)
    assert store.count_duplicate_finals() == 0

    by_id = {r.call_id: r for r in results}
    for fix in fixtures:
        cid = fix["call_id"]
        res = by_id[cid]
        assert res.processing_status == ProcessingStatus.COMPLETED
        assert all(ic.passed for ic in res.invariant_checks), f"Invariant failed on {cid}: {res.invariant_checks}"
        assert res.decision is not None
        assert res.decision.value == fix["expected_decision"], f"Mismatch on {cid}: got {res.decision}, expected {fix['expected_decision']} ({res.explanation})"
        for ev in res.redacted_evidence:
            assert not PAN_RE.search(ev)
            assert not AADHAAR_RE.search(ev)
        if fix["is_critical"]:
            assert res.decision != Decision.PASS


def test_idempotency_across_repeated_submissions(tmp_path: Path) -> None:
    db = tmp_path / "idem.db"
    cfg = Settings(db_path=db)
    store = AuditStorage(db)
    orch = build_trained_orchestrator(cfg, storage=store)

    call = {
        "call_id": "IDEM-CALL-001",
        "utterances": [
            {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent?"},
            {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 2.0, "text": "Yes, I consent."},
        ],
    }
    first = orch.audit_raw_call(call, persist=True)
    second = orch.audit_raw_call(call, persist=True)
    assert first.decision == second.decision
    assert first.policy_checksum == second.policy_checksum
    assert store.count_duplicate_finals() == 0
    assert store.summary_counts()["completed"] == 1
