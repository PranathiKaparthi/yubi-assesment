"""FastAPI REST API for BondPrecision fixed-income valuation."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

from src.config import Settings
from src.engine.pricing import price_bond
from src.services.scenarios import run_yield_shock_scenarios
from src.validators.input_validator import (
    inspect_bond_dataset,
    parse_bonds_csv,
    parse_bonds_json,
    validate_bond_payload,
)

settings = Settings.from_env()
app = FastAPI(title="BondPrecision API", version=settings.engine_version)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engine_version": settings.engine_version}


@app.post("/price")
def price_single(payload: dict[str, Any]) -> dict[str, Any]:
    out = validate_bond_payload(payload)
    if not out.valid or out.bond is None:
        raise HTTPException(status_code=422, detail=out.error_message)
    res = price_bond(out.bond, settings=settings)
    return {
        "result": res.model_dump(mode="json"),
        "scenarios": run_yield_shock_scenarios(out.bond),
    }


def _csv_safe(val: Any) -> str:
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(s)
        except ValueError:
            return "'" + s
    return s


@app.post("/price/batch")
async def price_batch_upload(
    file: UploadFile = File(...),
    fmt: str = Query(default="json", pattern="^(json|csv)$"),
) -> Any:
    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Upload exceeds size limit.")
    txt = raw_bytes.decode("utf-8", errors="replace")
    fname = (file.filename or "").lower()
    try:
        raw_records = parse_bonds_csv(txt) if fname.endswith(".csv") else parse_bonds_json(txt)
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=f"Malformed batch payload: {exc}") from exc
    valid_bonds, dq = inspect_bond_dataset(raw_records)
    results = [price_bond(b, settings=settings) for b in valid_bonds]

    if fmt == "csv":
        buf = io.StringIO()
        cols = ["instrument_id", "clean_price", "accrued_interest", "dirty_price", "yield_to_maturity", "modified_duration", "convexity", "dv01"]
        writer = csv.DictWriter(buf, fieldnames=cols)
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "instrument_id": _csv_safe(r.instrument_id),
                    "clean_price": str(r.clean_price),
                    "accrued_interest": str(r.accrued_interest),
                    "dirty_price": str(r.dirty_price),
                    "yield_to_maturity": r.yield_to_maturity,
                    "modified_duration": r.modified_duration,
                    "convexity": r.convexity,
                    "dv01": r.dv01,
                }
            )
        return PlainTextResponse(buf.getvalue(), media_type="text/csv")

    return JSONResponse(
        content={
            "data_quality": dq.to_dict(),
            "results": [r.model_dump(mode="json") for r in results[:200]],
        }
    )


@app.get("/metrics")
def get_metrics() -> JSONResponse:
    mpath = settings.base_dir / "reports" / "metrics.json"
    if not mpath.exists():
        return JSONResponse({"status": "not_generated"})
    return JSONResponse(json.loads(mpath.read_text(encoding="utf-8")))
