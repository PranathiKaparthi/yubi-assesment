"""Comprehensive boundary, invalid weights, empty/constant-price, correlation, and API tests for PortfolioGuard."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.api.app import app
from src.config import Settings
from src.domain.models import ClientAccountConfig, RiskProfile, TradeProposal, TradeSide
from src.engine.gateway import DeterministicTradeAuthorizationGateway
from src.metrics.collector import compute_account_metrics, compute_asset_return_correlations
from src.services.ledger import AccountLedger
from src.services.simulator import run_portfolio_simulation


def _cfg(**overrides: object) -> ClientAccountConfig:
    base: dict[str, object] = {
        "account_id": "ACC-EDGE-1",
        "client_name": "Edge Client",
        "risk_profile": RiskProfile.MODERATE,
        "investment_horizon_years": 10,
        "initial_cash": Decimal("100000"),
        "max_equity_weight": 0.60,
        "min_cash_weight": 0.05,
        "max_single_asset_weight": 0.40,
        "restricted_assets": ("ALT_ILLIQ",),
        "allow_illiquid": False,
        "target_weights": {"EQ_LARGE": 0.35, "BOND_GOVT": 0.35, "TBILL_LIQ": 0.25},
    }
    base.update(overrides)
    return ClientAccountConfig(**base)  # type: ignore[arg-type]


def test_invalid_portfolio_weights_and_ephemeral_secret() -> None:
    s1 = Settings.from_env()
    assert len(s1.gateway_secret) == 64

    with pytest.raises(ValidationError, match="Invalid target weight"):
        _cfg(target_weights={"EQ_LARGE": -0.10})
    with pytest.raises(ValidationError, match="Target weights sum"):
        _cfg(target_weights={"EQ_LARGE": 0.60, "BOND_GOVT": 0.55})


def test_empty_single_asset_constant_price_and_correlation() -> None:
    # Empty simulation handles 0 accounts without ZeroDivisionError
    empty_sim = run_portfolio_simulation([], settings=Settings(trading_days=10))
    assert empty_sim.aggregate_metrics["accounts_managed"] == 0
    assert empty_sim.invariant_summary["invariant_violations"] == 0

    # Constant price series & empty history
    acc = _cfg(account_id="ACC-CONST")
    ledger = AccountLedger(acc)
    assert compute_account_metrics(ledger)["cumulative_return"] is None

    ledger.daily_nav_history = [100_000.0, 100_000.0, 100_000.0]
    m_const = compute_account_metrics(ledger)
    assert m_const["annualized_volatility"] == 0.0
    assert m_const["sharpe_ratio"] is None
    assert compute_account_metrics(ledger, risk_free_rate=0.0)["sortino_ratio"] is None
    assert m_const["herfindahl_concentration"] == 0.0

    # Single-asset portfolio concentration
    ledger.holdings["BOND_GOVT"] = Decimal("500")
    ledger.last_known_prices["BOND_GOVT"] = 100.0
    m_single = compute_account_metrics(ledger)
    assert abs(m_single["effective_n_assets"] - 1.0) < 1e-6

    # Correlation matrix handles constant series cleanly without NaN
    corr = compute_asset_return_correlations(
        {
            "A": [100.0, 101.0, 102.0, 103.0],
            "CONST": [50.0, 50.0, 50.0, 50.0],
            "MISS": [100.0, None, 102.0, 103.0],
        }
    )
    assert corr["A"]["A"] == 1.0
    assert corr["CONST"]["A"] == 0.0 and corr["CONST"]["CONST"] == 1.0


def test_missing_price_negative_cash_and_duplicate_idempotency_rollback() -> None:
    acc = _cfg(account_id="ACC-ROLL", max_single_asset_weight=0.35)
    ledger = AccountLedger(acc)
    gw = DeterministicTradeAuthorizationGateway(Settings.from_env().gateway_secret)

    prop = TradeProposal(
        proposal_id="P-MISS",
        account_id="ACC-ROLL",
        day_index=0,
        ticker="EQ_LARGE",
        side=TradeSide.BUY,
        quantity=Decimal("10"),
        estimated_price=Decimal("100"),
        reason="missing price check",
        idempotency_key="IDEM-MISS",
    )
    dec_miss = gw.authorize_proposal(prop, acc, ledger, {"EQ_LARGE": None}, current_day=0)
    assert dec_miss.approved is False and "MISSING_OR_INVALID_MARKET_PRICE" in dec_miss.violation_codes

    # Concentration limit breach
    prop_big = prop.model_copy(update={"proposal_id": "P-BIG", "quantity": Decimal("400"), "idempotency_key": "IDEM-BIG"})
    dec_big = gw.authorize_proposal(prop_big, acc, ledger, {"EQ_LARGE": 100.0}, current_day=0)
    assert dec_big.approved is False and "CONCENTRATION_LIMIT_EXCEEDED" in dec_big.violation_codes

    # Execute valid trade, then test atomic duplicate idempotency block & rollback
    prop_ok = prop.model_copy(update={"proposal_id": "P-OK", "quantity": Decimal("50"), "idempotency_key": "IDEM-OK"})
    dec_ok = gw.authorize_proposal(prop_ok, acc, ledger, {"EQ_LARGE": 100.0}, current_day=0)
    assert dec_ok.approved and dec_ok.token is not None
    tr = gw.execute_authorized_trade(prop_ok, dec_ok.token, acc, ledger, {"EQ_LARGE": 100.0}, current_day=0)

    cash_before = ledger.cash
    with pytest.raises(ValueError, match="Duplicate idempotency_key"):
        ledger.apply_trade_atomically(tr)
    assert ledger.cash == cash_before

    bad_neg = tr.model_copy(update={"idempotency_key": "IDEM-NEG", "cash_delta": Decimal("-999999999")})
    with pytest.raises(ValueError, match="Negative cash"):
        ledger.apply_trade_atomically(bad_neg)
    assert ledger.cash == cash_before


def test_portfolioguard_api_account_404_and_metrics() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/accounts/NO-SUCH-ACC").status_code == 404
    met = client.get("/metrics").json()
    assert "asset_correlation_matrix" in met and "mean_effective_n_assets" in met
