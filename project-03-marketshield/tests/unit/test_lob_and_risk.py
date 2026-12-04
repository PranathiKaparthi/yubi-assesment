"""Unit tests for Limit Order Book price-time priority, partial fills, amend/cancel, and risk limits."""

from __future__ import annotations

import pytest

from src.domain.models import OrderStatus, RiskConfig, Side
from src.engine.order_book import LimitOrderBook
from src.engine.risk_manager import RiskManager


def test_price_time_priority_partial_fills_and_amend_cancel() -> None:
    book = LimitOrderBook(maker_fee_bps=1.0, taker_fee_bps=3.0)
    o1, _ = book.submit_order("M1", "P1", Side.SELL, 100.50, 10, tick=1)
    o2, _ = book.submit_order("M2", "P2", Side.SELL, 100.50, 10, tick=2)
    assert o1.status == OrderStatus.OPEN and o2.status == OrderStatus.OPEN

    # Taker buys 15 -> fills M1 completely (10) first, then M2 partially (5)
    t1, fills = book.submit_order("T1", "TAKER", Side.BUY, 100.50, 15, tick=3)
    assert t1.status == OrderStatus.FILLED
    assert len(fills) == 2
    assert fills[0].maker_order_id == "M1" and fills[0].quantity == 10
    assert fills[1].maker_order_id == "M2" and fills[1].quantity == 5
    assert o1.status == OrderStatus.FILLED
    assert o2.status == OrderStatus.PARTIALLY_FILLED and o2.remaining_quantity == 5

    # Illegal transition blocked
    with pytest.raises(RuntimeError):
        o1.transition(OrderStatus.OPEN)

    # Amend remaining M2 and cancel
    amended, _ = book.amend_order("M2", 100.60, 8, tick=4)
    assert o2.status == OrderStatus.CANCELLED
    assert book.cancel_order(amended.order_id) is True
    assert not book.is_crossed()
    assert book.verify_price_time_priority()


def test_risk_manager_outstanding_exposure_and_kill_switch() -> None:
    rm = RiskManager(RiskConfig(max_abs_inventory=20, max_order_size=10, max_loss_limit=500.0, stale_tick_threshold=5), 10_000.0)
    book = LimitOrderBook()
    book.submit_order("OPEN-1", "MM", Side.BUY, 99.0, 10, tick=1)

    # current_inventory=5 + open_buy=10 + new_buy=6 = 21 > 20 -> rejected
    ok, reason = rm.check_order_allowed(Side.BUY, 6, current_inventory=5, open_orders=book.open_orders_for("MM"))
    assert ok is False and "MAX_LONG_EXPOSURE" in reason

    # Loss limit breaches -> activates kill switch -> risk-increasing orders blocked, risk-reducing allowed
    rm.update_market_health(current_equity=9_400.0, ticks_since_external_flow=0)
    assert rm.kill_switch_active is True
    ok_inc, _ = rm.check_order_allowed(Side.BUY, 2, current_inventory=5, open_orders=[])
    ok_red, _ = rm.check_order_allowed(Side.SELL, 5, current_inventory=5, open_orders=[])
    assert ok_inc is False and ok_red is True
