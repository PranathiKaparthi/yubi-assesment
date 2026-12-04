"""Property-based Hypothesis tests for BondPrecision numerical invariants."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from src.domain.models import BondTermSheet, CouponFrequency, DayCountConvention
from src.engine.pricing import price_bond


@hyp_settings(max_examples=35, derandomize=True)
@given(
    face=st.sampled_from([Decimal("10"), Decimal("1000"), Decimal("10000000")]),
    cpn=st.decimals(min_value=Decimal("0.0"), max_value=Decimal("0.18"), places=4),
    ytm=st.floats(min_value=-0.03, max_value=0.40, allow_nan=False, allow_infinity=False),
    freq=st.sampled_from([CouponFrequency.ANNUAL, CouponFrequency.SEMI_ANNUAL, CouponFrequency.QUARTERLY]),
    dc=st.sampled_from(list(DayCountConvention)),
)
def test_price_monotonicity_and_dirty_clean_identity(
    face: Decimal,
    cpn: Decimal,
    ytm: float,
    freq: CouponFrequency,
    dc: DayCountConvention,
) -> None:
    bond = BondTermSheet(
        instrument_id="HYP-B1",
        face_value=face,
        coupon_rate=cpn,
        issue_date=date(2024, 1, 15),
        settlement_date=date(2025, 4, 10),
        maturity_date=date(2029, 1, 15),
        frequency=freq,
        day_count=dc,
        yield_to_maturity=ytm,
    )
    res = price_bond(bond)
    assert all(ic.passed for ic in res.invariant_checks)
    assert res.dirty_price >= res.clean_price >= Decimal("0")
