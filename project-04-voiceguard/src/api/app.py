"""FastAPI REST service for VoiceGuard AI compliance auditing."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

from src.config import Settings
from src.domain.policies import POLICY_REGISTRY
from src.main import build_trained_orchestrator
from src.services.storage import AuditStorage
from src.validators.input_validator import parse_csv_calls, parse_json_or_jsonl_stream

settings = Settings.from_env()
storage = AuditStorage(settings.base_dir / settings.db_path)
orchestrator = build_trained_orchestrator(settings, storage=storage)

app = FastAPI(
    title="VoiceGuard AI API",
    version=settings.engine_version,
    description="AI Voice Agent Safety & Deterministic Invariant Verification API (Local-First)",
)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "engine_version": settings.engine_version,
        "policy_version": settings.policy_version,
        "llm_enabled": settings.llm_enabled,
        "storage_summary": storage.summary_counts(),
    }


@app.get("/policies")
def list_policies() -> dict[str, Any]:
    return {
        "note": "Explicitly documented SYNTHETIC example policies (immutable checksum-verified).",
        "policies": [
            {
                "version": p.version,
                "title": p.title,
                "is_synthetic": p.is_synthetic,
                "checksum": p.checksum,
                "integrity_valid": p.verify_integrity(),
                "rules": [
                    {
                        "rule_id": r.rule_id,
                        "category": r.category.value,
                        "severity": r.severity.value,
                        "description": r.description,
                        "mandatory": r.mandatory,
                    }
                    for r in p.rules
                ],
            }
            for p in POLICY_REGISTRY.values()
        ],
    }


@app.post("/audit")
def audit_single_call(
    payload: dict[str, Any],
    policy_version: str = Query(default="v1.0.0"),
) -> dict[str, Any]:
    if policy_version not in POLICY_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unsupported policy_version: {policy_version}")
    res = orchestrator.audit_raw_call(payload, policy_version=policy_version, persist=True)
    return res.model_dump(mode="json")


@app.post("/audit/batch")
async def audit_batch_upload(
    file: UploadFile = File(...),
    policy_version: str = Query(default="v1.0.0"),
) -> dict[str, Any]:
    if policy_version not in POLICY_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unsupported policy_version: {policy_version}")

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds maximum allowed size limit.")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded.") from exc

    filename = (file.filename or "").lower()
    try:
        if filename.endswith(".csv"):
            records = parse_csv_calls(text, max_bytes=settings.max_upload_bytes)
        else:
            records = list(parse_json_or_jsonl_stream(text, max_bytes=settings.max_upload_bytes))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    results = orchestrator.audit_batch_optimized(records, policy_version=policy_version, persist=True)
    return {
        "submitted": len(records),
        "processed": len(results),
        "summary": storage.summary_counts(),
        "results": [r.model_dump(mode="json") for r in results[:100]],
    }


@app.get("/calls")
def list_calls(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    decision: str | None = Query(default=None),
) -> dict[str, Any]:
    rows = storage.list_records(limit=limit, offset=offset)
    if decision:
        rows = [r for r in rows if r.get("decision") == decision.upper()]
    return {"count": len(rows), "records": rows}


@app.get("/calls/{call_id}")
def get_call_detail(call_id: str, policy_version: str = Query(default="v1.0.0")) -> dict[str, Any]:
    rows = [r for r in storage.list_records(limit=5000, offset=0) if r["call_id"] == call_id and r["policy_version"] == policy_version]
    if not rows:
        raise HTTPException(status_code=404, detail=f"Call '{call_id}' not found.")
    return rows[0]


@app.get("/metrics")
def get_metrics() -> JSONResponse:
    metrics_path: Path = settings.base_dir / "reports" / "metrics.json"
    if not metrics_path.exists():
        return JSONResponse(content={"status": "not_generated", "storage_summary": storage.summary_counts()})
    return JSONResponse(content=json.loads(metrics_path.read_text(encoding="utf-8")))


def _csv_safe(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(s)
        except ValueError:
            return "'" + s
    return s


@app.get("/report/export")
def export_report(fmt: str = Query(default="json", pattern="^(json|csv)$")) -> Any:
    rows = storage.list_records(limit=5000, offset=0)
    # Strip raw transcript text from CSV summary and preserve only redacted fields
    if fmt == "json":
        return JSONResponse(
            content={
                "data_label": "SYNTHETIC_AND_REDACTED_AUDIT_REPORT",
                "summary": storage.summary_counts(),
                "records": rows,
            }
        )
    buf = io.StringIO()
    fieldnames = [
        "call_id",
        "policy_version",
        "processing_status",
        "decision",
        "severity",
        "confidence",
        "violation_categories_json",
        "evidence_locations_json",
        "redacted_evidence_json",
        "explanation",
        "latency_ms",
        "retry_count",
        "error_code",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_safe(row.get(k)) for k in fieldnames})
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=voiceguard_redacted_audit_report.csv"},
    )
