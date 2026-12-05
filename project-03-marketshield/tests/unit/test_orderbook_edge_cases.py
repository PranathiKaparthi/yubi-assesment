"""Comprehensive LOB, risk manager, validation, and boundary tests for MarketShield."""

from __future__ import annotations

import pytest

from src.domain.models import OrderStatus, OrderType, RiskConfig, Side
from src.engine.adversarial_sim import MarketTickEvent, run_market_making_simulation
from src.engine.order_book import LimitOrderBook
from src.engine.risk_manager import RiskManager
from src.validators.input_validator import validate_risk_config


def test_duplicate_invalid_empty_and_repeated_cancel_orderbook() -> None:
    book = LimitOrderBook()
    # Empty order book queries
    assert book.best_bid() is None
    assert book.best_ask() is None
    assert book.spread() is None
    assert book.mid_price(fallback=99.5) == 99.5
    assert book.top_imbalance() == 0.0
    assert book.depth_snapshot() == {"bids": [], "asks": []}
    assert book.cancel_order("MISSING") is False

    # Invalid price / quantity rejected
    with pytest.raises(ValueError, match="Invalid order"):
        book.submit_order("BAD-P", "P1", Side.BUY, 0.0, 5, tick=1)
    with pytest.raises(ValueError, match="Invalid order"):
        book.submit_order("BAD-NAN", "P1", Side.BUY, float("nan"), 5, tick=1)
    with pytest.raises(ValueError, match="Invalid order"):
        book.submit_order("BAD-Q", "P1", Side.BUY, 100.0, 0, tick=1)

    o1, _ = book.submit_order("O1", "P1", Side.BUY, 100.0, 10, tick=1)
    assert o1.status == OrderStatus.OPEN

    # Duplicate order_id rejected
    with pytest.raises(ValueError, match="Duplicate order_id"):
        book.submit_order("O1", "P1", Side.BUY, 100.0, 5, tick=2)

    # Invalid amend preserves original live order (validate-before-cancel)
    with pytest.raises(ValueError, match="Invalid amended"):
        book.amend_order("O1", -10.0, 5, tick=3)
    assert len(book.open_orders_for("P1")) == 1

    # Repeated cancel is idempotent (second call returns False)
    assert book.cancel_order("O1") is True
    assert book.cancel_order("O1") is False

    # Cannot amend already cancelled order
    with pytest.raises(ValueError, match="Cannot amend inactive"):
        book.amend_order("O1", 100.5, 5, tick=4)


def test_simultaneous_multi_level_sweep_and_market_order_cleanup() -> None:
    book = LimitOrderBook(maker_fee_bps=1.0, taker_fee_bps=3.0)
    book.submit_order("A1", "M1", Side.SELL, 100.0, 5, tick=1)
    book.submit_order("A2", "M2", Side.SELL, 100.0, 5, tick=1)
    book.submit_order("A3", "M3", Side.SELL, 100.5, 5, tick=1)

    # Market order for 20 sweeps 15 resting shares across levels, remainder cancels cleanly
    mkt, fills = book.submit_order("T-MKT", "TAKER", Side.BUY, 999.0, 20, tick=2, order_type=OrderType.MARKET)
    assert mkt.filled_quantity == 15
    assert mkt.status == OrderStatus.CANCELLED
    assert [f.maker_order_id for f in fills] == ["A1", "A2", "A3"]
    assert book.spread() is None
    assert book.verify_price_time_priority() is True


def test_risk_manager_all_rejection_branches_and_recovery() -> None:
    with pytest.raises(ValueError):
        validate_risk_config(RiskConfig(max_abs_inventory=0, max_order_size=10, max_loss_limit=100.0))
    with pytest.raises(ValueError):
        validate_risk_config(RiskConfig(max_abs_inventory=10, max_order_size=10, max_loss_limit=float("nan")))

    rm = RiskManager(RiskConfig(max_abs_inventory=10, max_order_size=5, max_loss_limit=100.0, stale_tick_threshold=3), 1000.0)
    assert rm.check_order_allowed(Side.BUY, 0, 0, []) == (False, "NON_POSITIVE_QUANTITY")
    assert rm.check_order_allowed(Side.BUY, 6, 0, []) == (False, "MAX_ORDER_SIZE_EXCEEDED")

    # Short exposure check with open sells
    book = LimitOrderBook()
    book.submit_order("S1", "MM", Side.SELL, 101.0, 6, tick=1)
    ok_short, reason_short = rm.check_order_allowed(Side.SELL, 3, current_inventory=-2, open_orders=book.open_orders_for("MM"))
    assert ok_short is False and "MAX_SHORT_EXPOSURE" in reason_short

    # Unexpected market-data interruption pauses quoting, then recovery unpauses when external flow resumes
    rm.update_market_health(current_equity=1000.0, ticks_since_external_flow=4)
    assert rm.check_order_allowed(Side.BUY, 2, 0, []) == (False, "STALE_MARKET_DATA")
    rm.update_market_health(current_equity=1000.0, ticks_since_external_flow=0)
    assert rm.check_order_allowed(Side.BUY, 2, 0, []) == (True, "OK")


def test_out_of_order_and_invalid_timestamp_events_rejected() -> None:
    e0 = MarketTickEvent(tick=0, regime="NORMAL", fundamental_price=100.0, taker_arrivals=(), background_bid_depth=5, background_ask_depth=5, liquidity_withdrawn=False)
    e1 = MarketTickEvent(tick=2, regime="NORMAL", fundamental_price=100.0, taker_arrivals=(), background_bid_depth=5, background_ask_depth=5, liquidity_withdrawn=False)
    e_ooo = MarketTickEvent(tick=1, regime="NORMAL", fundamental_price=100.0, taker_arrivals=(), background_bid_depth=5, background_ask_depth=5, liquidity_withdrawn=False)
    e_neg = MarketTickEvent(tick=-1, regime="NORMAL", fundamental_price=100.0, taker_arrivals=(), background_bid_depth=5, background_ask_depth=5, liquidity_withdrawn=False)

    from src.domain.models import StrategyMode

    with pytest.raises(ValueError, match="Out-of-order"):
        run_market_making_simulation([e0, e1, e_ooo], StrategyMode.FIXED_SPREAD)
    with pytest.raises(ValueError, match="Out-of-order"):
        run_market_making_simulation([e0, e0], StrategyMode.FIXED_SPREAD)
    with pytest.raises(ValueError, match="Invalid tick"):
        run_market_making_simulation([e_neg], StrategyMode.FIXED_SPREAD)
