"""Concurrency and thread-safety tests for SQLite WAL audit storage and orchestrator."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.config import Settings
from src.domain.models import ProcessingStatus
from src.main import build_trained_orchestrator
from src.services.storage import AuditStorage


def test_concurrent_duplicate_and_distinct_submissions(tmp_path: Path) -> None:
    db = tmp_path / "concurrent.db"
    cfg = Settings(db_path=db, worker_count=4)
    store = AuditStorage(db)
    orch = build_trained_orchestrator(cfg, storage=store)

    def _submit(i: int) -> str:
        # 20 threads hit 10 unique call_ids (2x duplicate contention per call_id)
        cid = f"CONC-CALL-{i % 10}"
        res = orch.audit_raw_call(
            {
                "call_id": cid,
                "utterances": [
                    {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent?"},
                    {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 2.0, "text": "Yes, I consent."},
                ],
            },
            persist=True,
        )
        assert res.processing_status == ProcessingStatus.COMPLETED
        return res.call_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        returned = list(pool.map(_submit, range(40)))

    assert len(returned) == 40
    assert store.count_duplicate_finals() == 0
    assert store.summary_counts()["completed"] == 10
