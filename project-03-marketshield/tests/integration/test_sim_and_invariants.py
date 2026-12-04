"""Integration, invariant, adversarial, and property-based tests for MarketShield."""

from __future__ import annotations

from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from src.api.app import app
from src.domain.models import Side, StrategyMode
from src.engine.adversarial_sim import generate_adversarial_event_stream, run_market_making_simulation
from src.engine.order_book import LimitOrderBook
from src.main import run_sample_evaluation
from src.services.tournament_adapter import OfficialYubiTournamentAdapterStub


def test_deterministic_replay_and_invariants_across_strategies() -> None:
    payload = run_sample_evaluation()
    assert payload["invariant_summary"]["total_invariant_violations"] == 0
    assert payload["tournament_integration_status"] == "AWAITING_OFFICIAL_SPEC"

    # Deterministic replay check under identical seed
    ev = generate_adversarial_event_stream(ticks=400, seed=77)
    r1 = run_market_making_simulation(ev, StrategyMode.AVELLANEDA_STOIKOV)
    r2 = run_market_making_simulation(ev, StrategyMode.AVELLANEDA_STOIKOV)
    assert r1.metrics["net_pnl_after_fees"] == r2.metrics["net_pnl_after_fees"]
    assert r1.metrics["mm_fills_count"] == r2.metrics["mm_fills_count"]
    assert r1.invariant_summary["invariant_violations"] == 0

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/tournament/status").json()["status"] == "AWAITING_OFFICIAL_INTEGRATION"
    assert client.post("/simulate?ticks=200").status_code == 200

    stub = OfficialYubiTournamentAdapterStub()
    try:
        stub.connect()
        assert False, "Expected NotImplementedError"
    except NotImplementedError:
        pass


@hyp_settings(max_examples=25, derandomize=True)
@given(
    prices=st.lists(st.floats(min_value=50.0, max_value=150.0, allow_nan=False, allow_infinity=False), min_size=4, max_size=20),
    qtys=st.lists(st.integers(min_value=1, max_value=25), min_size=4, max_size=20),
)
def test_lob_never_crossed_or_overfilled(prices: list[float], qtys: list[int]) -> None:
    book = LimitOrderBook()
    for i, (px, qty) in enumerate(zip(prices, qtys)):
        side = Side.BUY if i % 2 == 0 else Side.SELL
        book.submit_order(f"O-{i}", f"P-{i%3}", side, round(px, 2), qty, tick=i)
        assert not book.is_crossed()
        assert book.verify_price_time_priority()
    for o in book._orders.values():
        assert 0 <= o.filled_quantity <= o.quantity
