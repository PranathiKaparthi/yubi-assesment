"""Adversarial outage recovery, volatility shock, accounting conservation, and property tests for MarketShield."""

from __future__ import annotations

from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from src.api.app import app
from src.config import Settings
from src.domain.models import RiskConfig, Side, StrategyMode
from src.engine.adversarial_sim import (
    MarketTickEvent,
    generate_adversarial_event_stream,
    run_market_making_simulation,
)
from src.invariants.verifier import verify_all_strategy_invariants


def test_data_interruption_recovery_and_kill_switch_in_simulation() -> None:
    events: list[MarketTickEvent] = []
    # Phase 1: normal arrivals; Phase 2: 35-tick market-data feed outage (no taker arrivals); Phase 3: recovery
    for t in range(80):
        arrivals: tuple[tuple[str, Side, int, bool], ...] = ()
        if t < 15 or t >= 50:
            arrivals = (("NOISE_TAKER", Side.BUY if t % 2 == 0 else Side.SELL, 3, False),)
        events.append(
            MarketTickEvent(
                tick=t,
                regime="OUTAGE" if 15 <= t < 50 else "NORMAL",
                fundamental_price=100.0 + (0.05 if t % 2 == 0 else -0.05),
                taker_arrivals=arrivals,
                background_bid_depth=10,
                background_ask_depth=10,
                liquidity_withdrawn=False,
            )
        )
    rcfg = RiskConfig(max_abs_inventory=40, max_order_size=10, max_loss_limit=2000.0, stale_tick_threshold=10)
    res = run_market_making_simulation(events, StrategyMode.AVELLANEDA_STOIKOV, settings=Settings(), risk_config=rcfg)
    assert res.invariant_summary["invariant_violations"] == 0
    assert res.metrics["orders_rejected"] > 0

    import pytest
    with pytest.raises(ValueError, match="cannot be empty"):
        run_market_making_simulation([], StrategyMode.FIXED_SPREAD, settings=Settings(), risk_config=rcfg)

    # Extreme shock + tight max_loss_limit triggers kill switch safely with zero invariant breaches
    shock_events = generate_adversarial_event_stream(ticks=180, seed=99, adversarial_intensity=2.0)
    tight_rcfg = RiskConfig(max_abs_inventory=30, max_order_size=8, max_loss_limit=15.0, stale_tick_threshold=20)
    res_ks = run_market_making_simulation(shock_events, StrategyMode.FIXED_SPREAD, settings=Settings(), risk_config=tight_rcfg)
    inv = verify_all_strategy_invariants([res_ks])
    assert inv["total_invariant_violations"] == 0


def test_marketshield_api_routes() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/tournament/status").json()["status"] == "AWAITING_OFFICIAL_INTEGRATION"
    assert client.get("/metrics").status_code == 200


@hyp_settings(max_examples=8, deadline=None)
@given(
    seed=st.integers(min_value=1, max_value=500),
    intensity=st.floats(min_value=0.2, max_value=1.8),
)
def test_property_accounting_and_invariants_across_random_streams(seed: int, intensity: float) -> None:
    events = generate_adversarial_event_stream(ticks=150, seed=seed, adversarial_intensity=intensity)
    res = run_market_making_simulation(events, StrategyMode.ADAPTIVE_SIGNAL, settings=Settings())
    assert res.invariant_summary["invariant_violations"] == 0
    assert res.invariant_summary["duplicate_fills"] == 0
    assert res.invariant_summary["overfill_violations"] == 0
    assert res.invariant_summary["crossed_book_events"] == 0
    assert res.invariant_summary["max_inventory_breaches"] == 0
    assert res.invariant_summary["price_time_priority_ok"] is True
    assert res.invariant_summary["cash_inventory_reconciliation_error"] < 1e-6
