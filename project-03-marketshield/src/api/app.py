"""FastAPI REST API for MarketShield simulation and tournament status."""

from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from src.config import Settings
from src.domain.models import StrategyMode
from src.engine.adversarial_sim import generate_adversarial_event_stream, run_market_making_simulation
from src.services.tournament_adapter import OfficialYubiTournamentAdapterStub

settings = Settings.from_env()
app = FastAPI(title="MarketShield API", version=settings.engine_version)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engine_version": settings.engine_version}


@app.get("/tournament/status")
def tournament_status() -> dict[str, Any]:
    stub = OfficialYubiTournamentAdapterStub()
    return {
        "status": stub.status,
        "note": "Official Yubi market-making tournament API specification unavailable; running inside local simulation.",
    }


@app.post("/simulate")
def simulate(
    mode: StrategyMode = Query(default=StrategyMode.AVELLANEDA_STOIKOV),
    ticks: int = Query(default=1000, ge=100, le=10000),
    seed: int = Query(default=42),
    adversarial_intensity: float = Query(default=1.0, ge=0.0, le=2.0),
) -> dict[str, Any]:
    events = generate_adversarial_event_stream(ticks=ticks, seed=seed, adversarial_intensity=adversarial_intensity)
    res = run_market_making_simulation(events, mode=mode, settings=settings)
    return {
        "metrics": res.metrics,
        "invariant_summary": res.invariant_summary,
        "final_book_depth": res.final_book_depth,
        "timeline": res.timeline[-100:],
    }


@app.get("/metrics")
def get_metrics() -> JSONResponse:
    mpath = settings.base_dir / "reports" / "metrics.json"
    if not mpath.exists():
        return JSONResponse({"status": "not_generated"})
    return JSONResponse(json.loads(mpath.read_text(encoding="utf-8")))
