"""Regression tests for BondPrecision."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.domain.day_count import year_fraction
from src.domain.models import BondTermSheet, CouponFrequency, DayCountConvention
from src.engine.pricing import price_bond


def test_regression_zero_coupon_discounts_from_settlement_not_issue() -> None:
    """Zero-coupon bond issued 1 year prior to settlement must discount over remaining settlement->maturity horizon."""
    zcb = BondTermSheet(
        instrument_id="REG-ZCB-SETTLE",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        issue_date=date(2023, 1, 1),
        settlement_date=date(2025, 1, 1),
        maturity_date=date(2028, 1, 1),
        frequency=CouponFrequency.ZERO,
        day_count=DayCountConvention.ACT_365_FIXED,
        yield_to_maturity=0.07,
    )
    res = price_bond(zcb)
    t_rem = year_fraction(zcb.settlement_date, zcb.maturity_date, DayCountConvention.ACT_365_FIXED, frequency=1)
    expected = 1000.0 * (1.07 ** (-t_rem))
    assert abs(float(res.clean_price) - expected) < 1e-6
