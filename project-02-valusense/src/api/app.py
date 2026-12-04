"""FastAPI REST API for ValuSense AI illiquid asset valuation."""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from data.generator import generate_chronological_splits
from src.config import Settings
from src.engine.valuation import ValuSenseEngine
from src.validators.input_validator import validate_observation

settings = Settings.from_env()
app = FastAPI(title="ValuSense AI API", version=settings.engine_version)

_ENGINE: ValuSenseEngine | None = None


def _get_engine() -> ValuSenseEngine:
    global _ENGINE
    if _ENGINE is None:
        train, cal, _ = generate_chronological_splits(n_train=900, n_cal=350, n_test=100, seed=settings.random_seed)
        eng = ValuSenseEngine(settings)
        eng.fit_and_calibrate(train, cal)
        _ENGINE = eng
    return _ENGINE


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "model_version": settings.model_version, "data_version": settings.data_version}


@app.post("/value")
def value_instrument(payload: dict[str, Any]) -> dict[str, Any]:
    obs, err = validate_observation(payload)
    if obs is None:
        raise HTTPException(status_code=422, detail=err)
    pred = _get_engine().predict([obs])[0]
    return pred.model_dump(mode="json")


@app.get("/metrics")
def get_metrics() -> JSONResponse:
    mpath = settings.base_dir / "reports" / "metrics.json"
    if not mpath.exists():
        return JSONResponse({"status": "not_generated"})
    return JSONResponse(json.loads(mpath.read_text(encoding="utf-8")))
