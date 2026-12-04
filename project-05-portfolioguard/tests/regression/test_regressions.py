"""Regression tests for PortfolioGuard AI."""

from __future__ import annotations

from data.generator import generate_client_accounts
from src.config import Settings
from src.services.simulator import run_portfolio_simulation


def test_regression_cash_buffer_prevents_daily_micro_churn() -> None:
    """Target allocation leaves a 1% cash buffer above min_cash_weight so normal ticks do not trigger daily churn."""
    accounts = generate_client_accounts(num_accounts=5, seed=42)
    sim = run_portfolio_simulation(accounts, settings=Settings(num_accounts=5, trading_days=60), inject_adversarial_proposals=False)
    assert sim.invariant_summary["invariant_violations"] == 0
    # Average executed trades per account over 60 days should stay well below daily churn (< 60 trades)
    avg_trades = sim.aggregate_metrics["executed_trades"] / 5.0
    assert avg_trades < 50.0
