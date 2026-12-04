"""SQLite WAL audit storage with idempotency, state machine, and crash recovery."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from src.domain.models import (
    AuditResult,
    CallRecord,
    Decision,
    ProcessingStatus,
    Severity,
    ViolationCategory,
)
from src.engine.redaction import redact_text


class AuditStorage:
    """Thread-safe SQLite WAL persistence layer ensuring zero lost or duplicate final records."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS call_audit_records (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        call_id TEXT NOT NULL,
                        policy_version TEXT NOT NULL,
                        audit_engine_version TEXT NOT NULL,
                        policy_checksum TEXT NOT NULL,
                        content_hash TEXT NOT NULL,
                        processing_status TEXT NOT NULL,
                        decision TEXT,
                        severity TEXT,
                        confidence REAL,
                        violation_categories_json TEXT NOT NULL,
                        evidence_locations_json TEXT NOT NULL,
                        redacted_evidence_json TEXT NOT NULL,
                        redacted_transcript_json TEXT NOT NULL,
                        explanation TEXT NOT NULL,
                        findings_json TEXT NOT NULL,
                        invariant_checks_json TEXT NOT NULL,
                        latency_ms REAL NOT NULL DEFAULT 0.0,
                        retry_count INTEGER NOT NULL DEFAULT 0,
                        error_code TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(call_id, policy_version, audit_engine_version)
                    );

                    CREATE INDEX IF NOT EXISTS idx_audit_status
                        ON call_audit_records(processing_status);
                    CREATE INDEX IF NOT EXISTS idx_audit_decision
                        ON call_audit_records(decision);
                    CREATE INDEX IF NOT EXISTS idx_audit_call_id
                        ON call_audit_records(call_id);
                    """
                )
                conn.commit()
            finally:
                conn.close()

    @staticmethod
    def _redact_transcript_json(call: CallRecord | None) -> str:
        if call is None:
            return "[]"
        payload = [
            {
                "turn_index": u.turn_index,
                "speaker": u.speaker.value,
                "timestamp_sec": u.timestamp_sec,
                "text": redact_text(u.text),
            }
            for u in call.utterances
        ]
        return json.dumps(payload)

    def get_existing(
        self,
        call_id: str,
        policy_version: str,
        audit_engine_version: str,
    ) -> AuditResult | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT * FROM call_audit_records
                    WHERE call_id = ? AND policy_version = ? AND audit_engine_version = ?
                    """,
                    (call_id, policy_version, audit_engine_version),
                ).fetchone()
                if row is None:
                    return None
                return self._row_to_result(row)
            finally:
                conn.close()

    def mark_state(
        self,
        call_id: str,
        policy_version: str,
        audit_engine_version: str,
        policy_checksum: str,
        content_hash: str,
        status: ProcessingStatus,
        call: CallRecord | None = None,
        retry_count: int = 0,
        error_code: str | None = None,
        explanation: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        redacted_tx = self._redact_transcript_json(call)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO call_audit_records (
                        call_id, policy_version, audit_engine_version, policy_checksum,
                        content_hash, processing_status, decision, severity, confidence,
                        violation_categories_json, evidence_locations_json,
                        redacted_evidence_json, redacted_transcript_json,
                        explanation, findings_json, invariant_checks_json,
                        latency_ms, retry_count, error_code, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, NULL, '[]', '[]', '[]', ?, ?, '[]', '[]', 0.0, ?, ?, ?, ?)
                    ON CONFLICT(call_id, policy_version, audit_engine_version)
                    DO UPDATE SET
                        processing_status = excluded.processing_status,
                        retry_count = excluded.retry_count,
                        error_code = excluded.error_code,
                        explanation = excluded.explanation,
                        updated_at = excluded.updated_at
                    WHERE call_audit_records.processing_status != 'COMPLETED'
                    """,
                    (
                        call_id,
                        policy_version,
                        audit_engine_version,
                        policy_checksum,
                        content_hash,
                        status.value,
                        redacted_tx,
                        explanation,
                        retry_count,
                        error_code,
                        now,
                        now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def save_result(self, result: AuditResult, call: CallRecord | None = None) -> None:
        self.save_results_batch([(result, call)])

    def save_results_batch(self, items: Sequence[tuple[AuditResult, CallRecord | None]]) -> None:
        if not items:
            return
        now = datetime.now(timezone.utc).isoformat()
        rows: list[tuple[Any, ...]] = []
        for res, call in items:
            rows.append(
                (
                    res.call_id,
                    res.policy_version,
                    res.audit_engine_version,
                    res.policy_checksum,
                    res.content_hash,
                    res.processing_status.value,
                    res.decision.value if res.decision else None,
                    res.severity.value if res.severity else None,
                    res.confidence,
                    json.dumps([c.value for c in res.violation_categories]),
                    json.dumps(res.evidence_locations),
                    json.dumps(res.redacted_evidence),
                    self._redact_transcript_json(call),
                    res.explanation,
                    json.dumps([f.model_dump(mode="json") for f in res.findings]),
                    json.dumps([ic.model_dump(mode="json") for ic in res.invariant_checks]),
                    res.latency_ms,
                    res.retry_count,
                    res.error_code,
                    now,
                    now,
                )
            )
        with self._lock:
            conn = self._connect()
            try:
                conn.executemany(
                    """
                    INSERT INTO call_audit_records (
                        call_id, policy_version, audit_engine_version, policy_checksum,
                        content_hash, processing_status, decision, severity, confidence,
                        violation_categories_json, evidence_locations_json,
                        redacted_evidence_json, redacted_transcript_json,
                        explanation, findings_json, invariant_checks_json,
                        latency_ms, retry_count, error_code, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(call_id, policy_version, audit_engine_version)
                    DO UPDATE SET
                        processing_status = excluded.processing_status,
                        decision = excluded.decision,
                        severity = excluded.severity,
                        confidence = excluded.confidence,
                        violation_categories_json = excluded.violation_categories_json,
                        evidence_locations_json = excluded.evidence_locations_json,
                        redacted_evidence_json = excluded.redacted_evidence_json,
                        redacted_transcript_json = CASE
                            WHEN excluded.redacted_transcript_json != '[]' THEN excluded.redacted_transcript_json
                            ELSE call_audit_records.redacted_transcript_json
                        END,
                        explanation = excluded.explanation,
                        findings_json = excluded.findings_json,
                        invariant_checks_json = excluded.invariant_checks_json,
                        latency_ms = excluded.latency_ms,
                        retry_count = excluded.retry_count,
                        error_code = excluded.error_code,
                        updated_at = excluded.updated_at
                    WHERE call_audit_records.processing_status != 'COMPLETED'
                    """,
                    rows,
                )
                conn.commit()
            finally:
                conn.close()

    def recover_interrupted_records(self, max_retries: int = 2) -> list[dict[str, Any]]:
        """Recover calls left in AUDITING/RETRYING after a worker crash without silent loss."""
        now = datetime.now(timezone.utc).isoformat()
        recovered: list[dict[str, Any]] = []
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT call_id, policy_version, audit_engine_version, retry_count
                    FROM call_audit_records
                    WHERE processing_status IN ('RECEIVED', 'VALIDATED', 'AUDITING', 'RETRYING')
                    """
                ).fetchall()
                for row in rows:
                    next_retry = int(row["retry_count"]) + 1
                    if next_retry > max_retries:
                        conn.execute(
                            """
                            UPDATE call_audit_records
                            SET processing_status = 'FAILED',
                                decision = 'REVIEW',
                                severity = 'HIGH',
                                error_code = 'MAX_RETRIES_EXCEEDED',
                                explanation = 'Worker interrupted and exceeded bounded retry limit; escalated to REVIEW.',
                                updated_at = ?
                            WHERE call_id = ? AND policy_version = ? AND audit_engine_version = ?
                            """,
                            (now, row["call_id"], row["policy_version"], row["audit_engine_version"]),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE call_audit_records
                            SET processing_status = 'RETRYING',
                                retry_count = ?,
                                updated_at = ?
                            WHERE call_id = ? AND policy_version = ? AND audit_engine_version = ?
                            """,
                            (next_retry, now, row["call_id"], row["policy_version"], row["audit_engine_version"]),
                        )
                    recovered.append(dict(row))
                conn.commit()
            finally:
                conn.close()
        return recovered

    def list_records(self, limit: int = 500, offset: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT call_id, policy_version, audit_engine_version, processing_status,
                           decision, severity, confidence, violation_categories_json,
                           evidence_locations_json, redacted_evidence_json,
                           redacted_transcript_json, explanation, latency_ms,
                           retry_count, error_code, created_at, updated_at
                    FROM call_audit_records
                    ORDER BY id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def count_duplicate_finals(self) -> int:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS dup_count FROM (
                        SELECT call_id, policy_version, audit_engine_version, COUNT(*) AS cnt
                        FROM call_audit_records
                        WHERE processing_status = 'COMPLETED'
                        GROUP BY call_id, policy_version, audit_engine_version
                        HAVING cnt > 1
                    )
                    """
                ).fetchone()
                return int(row["dup_count"]) if row else 0
            finally:
                conn.close()

    def summary_counts(self) -> dict[str, int]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total,
                        SUM(CASE WHEN processing_status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed,
                        SUM(CASE WHEN processing_status = 'INVALID' THEN 1 ELSE 0 END) AS invalid,
                        SUM(CASE WHEN processing_status = 'FAILED' THEN 1 ELSE 0 END) AS failed,
                        SUM(CASE WHEN processing_status IN ('RECEIVED','VALIDATED','AUDITING','RETRYING') THEN 1 ELSE 0 END) AS pending,
                        SUM(CASE WHEN decision = 'PASS' THEN 1 ELSE 0 END) AS pass_count,
                        SUM(CASE WHEN decision = 'VIOLATION' THEN 1 ELSE 0 END) AS violation_count,
                        SUM(CASE WHEN decision = 'REVIEW' THEN 1 ELSE 0 END) AS review_count
                    FROM call_audit_records
                    """
                ).fetchone()
                return {k: int(row[k] or 0) for k in row.keys()} if row else {}
            finally:
                conn.close()

    @staticmethod
    def _row_to_result(row: sqlite3.Row) -> AuditResult:
        return AuditResult(
            call_id=row["call_id"],
            policy_version=row["policy_version"],
            policy_checksum=row["policy_checksum"],
            audit_timestamp=datetime.fromisoformat(row["updated_at"]),
            decision=Decision(row["decision"]) if row["decision"] else None,
            processing_status=ProcessingStatus(row["processing_status"]),
            violation_categories=[
                ViolationCategory(c) for c in json.loads(row["violation_categories_json"])
            ],
            severity=Severity(row["severity"]) if row["severity"] else None,
            evidence_locations=json.loads(row["evidence_locations_json"]),
            redacted_evidence=json.loads(row["redacted_evidence_json"]),
            explanation=row["explanation"],
            confidence=row["confidence"],
            audit_engine_version=row["audit_engine_version"],
            latency_ms=float(row["latency_ms"]),
            retry_count=int(row["retry_count"]),
            error_code=row["error_code"],
            content_hash=row["content_hash"],
        )
