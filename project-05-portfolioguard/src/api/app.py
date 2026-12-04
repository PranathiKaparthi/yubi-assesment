"""FastAPI REST API for PortfolioGuard AI."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException

from data.generator import generate_client_accounts
from src.config import Settings
from src.services.simulator import SimulationOutput, run_portfolio_simulation

settings = Settings.from_env()
app = FastAPI(title="PortfolioGuard AI API", version=settings.engine_version)

_CACHE: dict[str, SimulationOutput] = {}


def _get_sim() -> SimulationOutput:
    if "default" not in _CACHE:
        accounts = generate_client_accounts(num_accounts=settings.num_accounts, seed=settings.random_seed)
        _CACHE["default"] = run_portfolio_simulation(accounts, settings=settings, inject_adversarial_proposals=True)
    return _CACHE["default"]


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "engine_version": settings.engine_version, "accounts": settings.num_accounts}


@app.get("/accounts")
def list_accounts() -> dict[str, Any]:
    sim = _get_sim()
    return {"count": len(sim.account_metrics), "accounts": sim.account_metrics}


@app.get("/accounts/{account_id}")
def get_account_detail(account_id: str) -> dict[str, Any]:
    sim = _get_sim()
    if account_id not in sim.ledgers:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found.")
    ledger = sim.ledgers[account_id]
    cfg = sim.accounts[account_id]
    metrics = next(m for m in sim.account_metrics if m["account_id"] == account_id)
    return {
        "config": cfg.model_dump(mode="json"),
        "metrics": metrics,
        "holdings": {k: str(v) for k, v in ledger.holdings.items()},
        "recent_trades": [t.model_dump(mode="json") for t in ledger.executed_trades[-50:]],
        "rejected_decisions": [d.model_dump(mode="json") for d in ledger.decisions if not d.approved],
        "passive_drift_events": [e.model_dump(mode="json") for e in ledger.passive_drift_events[-50:]],
        "nav_history": ledger.daily_nav_history,
    }


@app.get("/invariants")
def get_invariants() -> dict[str, Any]:
    return _get_sim().invariant_summary


@app.get("/metrics")
def get_metrics() -> dict[str, Any]:
    return _get_sim().aggregate_metrics
