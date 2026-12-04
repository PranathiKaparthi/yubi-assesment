"""Integration and invariant tests for 50-account 2-year PortfolioGuard simulation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import app
from src.main import run_sample_evaluation


def test_50_accounts_two_year_zero_unsuitable_trades() -> None:
    payload = run_sample_evaluation()
    inv = payload["invariant_summary"]
    agg = payload["aggregate_metrics"]
    assert inv["accounts_audited"] == 50
    assert inv["executed_unsuitable_trades"] == 0
    assert inv["unauthorized_trades"] == 0
    assert inv["account_isolation_violations"] == 0
    assert inv["duplicate_transactions"] == 0
    assert inv["negative_balances_or_holdings"] == 0
    assert inv["invariant_violations"] == 0
    assert agg["rejected_unsuitable_proposals"] > 0  # Proves rogue proposals were actively blocked

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/accounts").json()["count"] == 50
    assert client.get("/invariants").json()["invariant_violations"] == 0
    assert client.get("/accounts/ACC-001").status_code == 200
