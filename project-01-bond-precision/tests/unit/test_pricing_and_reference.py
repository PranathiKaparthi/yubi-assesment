"""Unit tests comparing pricing engine against independent 50-digit Decimal reference and yield curves."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.domain.day_count import year_fraction
from src.domain.models import BondTermSheet, CouponFrequency, DayCountConvention, InterpolationMethod
from src.engine.pricing import price_bond
from src.engine.reference_calculator import reference_regular_bond_price, reference_solve_ytm_bisection
from src.engine.yield_curve import YieldCurve, YieldCurvePoint
from src.services.scenarios import run_yield_shock_scenarios


def test_par_bond_and_reference_agreement() -> None:
    bond = BondTermSheet(
        instrument_id="REF-PAR-1",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        issue_date=date(2024, 1, 15),
        settlement_date=date(2025, 1, 15),
        maturity_date=date(2029, 1, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
        yield_to_maturity=0.06,
    )
    res = price_bond(bond)
    assert abs(float(res.clean_price) - 1000.0) < 1e-6
    assert float(res.accrued_interest) == 0.0

    ref = reference_regular_bond_price(
        face_value=Decimal("1000"),
        annual_coupon_rate=Decimal("0.06"),
        annual_yield=Decimal("0.06"),
        frequency=2,
        periods_remaining=8,
        fraction_to_next_coupon=Decimal("0.5"),
    )
    assert abs(float(res.dirty_price) - float(ref.dirty_price)) < 1e-7
    assert abs(res.modified_duration - float(ref.modified_duration)) < 1e-6
    assert abs(res.convexity - float(ref.convexity)) < 1e-5
    assert abs(res.dv01 - float(ref.dv01)) < 1e-6

    # Price-to-YTM-to-Price round trip against independent bisection
    from_price = bond.model_copy(update={"yield_to_maturity": None, "market_clean_price": Decimal("965.50")})
    res_p = price_bond(from_price)
    ref_y = reference_solve_ytm_bisection(
        Decimal("1000"), Decimal("0.06"), Decimal(str(res_p.dirty_price)), 2, 8, Decimal("0.5")
    )
    assert abs(res_p.yield_to_maturity - float(ref_y)) < 1e-9


def test_zero_coupon_and_yield_curve_interpolation() -> None:
    zcb = BondTermSheet(
        instrument_id="ZCB-1",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        issue_date=date(2024, 1, 1),
        settlement_date=date(2025, 1, 1),
        maturity_date=date(2030, 1, 1),
        frequency=CouponFrequency.ZERO,
        day_count=DayCountConvention.ACT_365_FIXED,
        yield_to_maturity=0.08,
    )
    res_z = price_bond(zcb)
    assert float(res_z.accrued_interest) == 0.0
    t_rem = year_fraction(zcb.settlement_date, zcb.maturity_date, DayCountConvention.ACT_365_FIXED, frequency=1)
    assert abs(float(res_z.clean_price) - 1000.0 * (1.08 ** (-t_rem))) < 1e-5

    pts = [YieldCurvePoint(0.5, 0.05), YieldCurvePoint(2.0, 0.06), YieldCurvePoint(5.0, 0.07), YieldCurvePoint(10.0, 0.075)]
    for method in InterpolationMethod:
        yc = YieldCurve(pts, method=method)
        df = yc.discount_factor(3.5)
        assert 0.0 < df < 1.0
        yc_shifted = yc.parallel_shift(100.0)
        assert yc_shifted.zero_rate(3.5) > yc.zero_rate(3.5)
        p_curve = price_bond(zcb.model_copy(update={"yield_to_maturity": None}), yield_curve=yc)
        assert p_curve.pricing_mode.startswith("YIELD_CURVE_")
        assert p_curve.dirty_price > Decimal("0")


def test_demand_elasticity_is_distinct_from_duration() -> None:
    bond = BondTermSheet(
        instrument_id="DEM-1",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        issue_date=date(2024, 1, 1),
        settlement_date=date(2025, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_to_maturity=0.06,
        demand_base_qty=1000.0,
        demand_price_elasticity=-1.5,
    )
    rows = run_yield_shock_scenarios(bond, shocks_bps=(-100, 0, 100))
    # Lower price (at +100 bps) -> higher quantity demanded (negative elasticity)
    assert rows[2]["clean_price"] < rows[1]["clean_price"]
    assert rows[2]["demand_quantity"] > rows[1]["demand_quantity"]
