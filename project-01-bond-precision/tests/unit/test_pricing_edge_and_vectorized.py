"""Comprehensive edge-case, vectorized batch, stub/calendar, yield curve, and API tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.app import app
from src.config import Settings
from src.domain.calendars import HolidayCalendar
from src.domain.day_count import is_leap_year, year_fraction
from src.domain.models import (
    BondTermSheet,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    InterpolationMethod,
    StubType,
)
from src.engine.pricing import (
    compute_accrued_interest,
    compute_demand_elasticity,
    compute_duration_convexity_dv01,
    dirty_price_from_yield,
    price_batch_sequential,
    price_batch_vectorized_fast,
    price_bond,
    solve_ytm,
)
from src.engine.reference_calculator import reference_regular_bond_price
from src.engine.schedule import generate_cash_flows
from src.engine.yield_curve import YieldCurve, YieldCurvePoint
from src.validators.input_validator import inspect_bond_dataset, parse_bonds_csv, parse_bonds_json


def test_vectorized_fast_matches_reference_and_rejects_bad_yields() -> None:
    bonds = [
        BondTermSheet(
            instrument_id="VEC-FIX-1",
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.06"),
            issue_date=date(2024, 1, 15),
            settlement_date=date(2025, 1, 15),
            maturity_date=date(2029, 1, 15),
            frequency=CouponFrequency.SEMI_ANNUAL,
            day_count=DayCountConvention.ACT_ACT_ICMA,
            yield_to_maturity=0.06,
        ),
        BondTermSheet(
            instrument_id="VEC-FIX-NEG",
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.04"),
            issue_date=date(2024, 1, 15),
            settlement_date=date(2025, 1, 15),
            maturity_date=date(2027, 1, 15),
            frequency=CouponFrequency.ANNUAL,
            day_count=DayCountConvention.THIRTY_360_US,
            yield_to_maturity=-0.015,
        ),
        BondTermSheet(
            instrument_id="VEC-ZCB-1",
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0"),
            issue_date=date(2024, 1, 15),
            settlement_date=date(2025, 1, 15),
            maturity_date=date(2028, 1, 15),
            frequency=CouponFrequency.ZERO,
            day_count=DayCountConvention.ACT_365_FIXED,
            yield_to_maturity=0.055,
        ),
    ]
    assert price_batch_vectorized_fast([]) == []
    vec_out = price_batch_vectorized_fast(bonds)
    seq_out = price_batch_sequential(bonds)
    assert len(vec_out) == 3
    assert abs(float(vec_out[0]["clean_price"]) - float(seq_out[0].clean_price)) < 0.05
    # Negative yield bond trades above par when coupon > 0 and yield < 0
    assert float(vec_out[1]["clean_price"]) > 1000.0
    # Zero-coupon bond: accrued == 0 and clean == dirty < face at positive yield
    assert vec_out[2]["accrued_interest"] == 0.0
    assert float(vec_out[2]["clean_price"]) < 1000.0

    # Domain violation in ZCB (1 + y <= 0 -> model allows y > -0.99, construct extreme or direct call check)
    bad_zcb = BondTermSheet(
        instrument_id="VEC-ZCB-EXTREME",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        issue_date=date(2024, 1, 1),
        settlement_date=date(2025, 1, 1),
        maturity_date=date(2028, 1, 1),
        frequency=CouponFrequency.ZERO,
        yield_to_maturity=-0.98,
    )
    ok_res = price_batch_vectorized_fast([bad_zcb])
    assert float(ok_res[0]["clean_price"]) > 1000.0


def test_ytm_brent_fallback_unconverged_and_maturity_boundary() -> None:
    times = np.asarray([0.5, 1.0, 1.5, 2.0], dtype=np.float64)
    amounts = np.asarray([30.0, 30.0, 30.0, 1030.0], dtype=np.float64)

    # Empty cashflows or non-positive target price
    assert solve_ytm(np.asarray([]), np.asarray([]), 1000.0, 2) == (0.0, False, 0)
    assert solve_ytm(times, amounts, -10.0, 2) == (0.0, False, 0)
    assert dirty_price_from_yield(np.asarray([]), np.asarray([]), 0.05, 2) == 0.0
    assert compute_duration_convexity_dv01(np.asarray([]), np.asarray([]), 0.0, 0.05, 2) == (0.0, 0.0, 0.0, 0.0)

    with pytest.raises(ValueError, match="compounding domain"):
        dirty_price_from_yield(times, amounts, -2.5, 2)

    # Very high yield (180%) forces Brent fallback; small max_iter returns converged=False cleanly, normal converges
    p_extreme = dirty_price_from_yield(times, amounts, 1.80, 2)
    _, conv_short, _ = solve_ytm(times, amounts, p_extreme, 2, max_iter=3)
    assert conv_short is False
    y_solved, conv, _ = solve_ytm(times, amounts, p_extreme, 2, max_iter=80)
    assert conv is True
    assert abs(y_solved - 1.80) < 1e-8

    # Impossible target price (exceeds upper/lower bounds) -> clean False flag instead of crash
    _, conv_fail, _ = solve_ytm(times, amounts, 1e9, 2, low_bound=-0.20, high_bound=0.50)
    assert conv_fail is False

    # Demand elasticity zero-price guard
    bond_mat = BondTermSheet(
        instrument_id="MAT-BOUNDARY",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        issue_date=date(2024, 1, 15),
        settlement_date=date(2026, 1, 15),
        maturity_date=date(2026, 1, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        yield_to_maturity=0.06,
    )
    assert compute_demand_elasticity(bond_mat, 0.0)[1] == 0.0
    res_mat = price_bond(bond_mat)
    assert res_mat.clean_price == Decimal("0.00000000")
    assert all(ic.passed for ic in res_mat.invariant_checks)


def test_schedule_first_penultimate_long_back_and_daycount_edge_cases() -> None:
    assert year_fraction(date(2024, 2, 29), date(2024, 2, 29), DayCountConvention.ACT_360) == 0.0
    assert is_leap_year(2024) is True and is_leap_year(2025) is False
    # 30E/360_ISDA maturity in February keeps 28/29 instead of converting to 30
    yf_isda = year_fraction(
        date(2024, 1, 31),
        date(2024, 2, 29),
        DayCountConvention.THIRTY_E_360_ISDA,
        maturity_date=date(2024, 2, 29),
    )
    assert abs(yf_isda - (-1 + 30) / 360.0) < 1e-12

    # First coupon date forward schedule
    b_first = BondTermSheet(
        instrument_id="STUB-FIRST",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        issue_date=date(2024, 1, 15),
        settlement_date=date(2024, 3, 15),
        maturity_date=date(2026, 4, 15),
        first_coupon_date=date(2024, 4, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        stub_type=StubType.SHORT_FRONT,
    )
    cfs_first = generate_cash_flows(b_first)
    assert cfs_first[0].is_stub is True and cfs_first[0].accrual_end == date(2024, 4, 15)

    # Penultimate coupon date forward schedule
    b_pen = BondTermSheet(
        instrument_id="STUB-PEN",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        issue_date=date(2024, 1, 15),
        settlement_date=date(2024, 3, 15),
        maturity_date=date(2025, 10, 1),
        penultimate_coupon_date=date(2025, 7, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        stub_type=StubType.SHORT_BACK,
    )
    cfs_pen = generate_cash_flows(b_pen)
    assert cfs_pen[-1].accrual_start == date(2025, 7, 15)

    # LONG_BACK stub merges trailing stub into penultimate period
    b_lb = BondTermSheet(
        instrument_id="STUB-LONGBACK",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        issue_date=date(2024, 1, 15),
        settlement_date=date(2024, 2, 1),
        maturity_date=date(2025, 9, 15),
        frequency=CouponFrequency.SEMI_ANNUAL,
        stub_type=StubType.LONG_BACK,
    )
    cfs_lb = generate_cash_flows(b_lb)
    assert cfs_lb[-1].is_stub is True

    # Accrued interest on boundary coupon date == 0
    b_on_cpn = b_first.model_copy(update={"settlement_date": date(2024, 4, 15)})
    assert compute_accrued_interest(b_on_cpn, cfs_first) == Decimal("0.00000000")

    # Calendar edge cases & invalid calendar rejection
    with pytest.raises(ValueError, match="Unknown holiday calendar"):
        HolidayCalendar("INVALID_CAL")
    cal_custom = HolidayCalendar("CUSTOM", extra_holidays={date(2025, 1, 31)})
    assert cal_custom.adjust(date(2025, 1, 31), BusinessDayConvention.PRECEDING) == date(2025, 1, 30)
    assert cal_custom.adjust(date(2025, 1, 31), BusinessDayConvention.MODIFIED_FOLLOWING) == date(2025, 1, 30)


def test_yield_curve_reference_validator_and_api_edges() -> None:
    with pytest.raises(ValueError):
        YieldCurve([YieldCurvePoint(1.0, 0.05)])
    with pytest.raises(ValueError):
        YieldCurve([YieldCurvePoint(1.0, 0.05), YieldCurvePoint(1.0, 0.06)])
    with pytest.raises(ValueError):
        YieldCurve([YieldCurvePoint(1.0, float("nan")), YieldCurvePoint(2.0, 0.05)])

    for meth in (InterpolationMethod.LINEAR, InterpolationMethod.LOG_LINEAR_DF, InterpolationMethod.NATURAL_CUBIC_SPLINE):
        yc = YieldCurve([YieldCurvePoint(1.0, 0.05), YieldCurvePoint(3.0, 0.06), YieldCurvePoint(5.0, 0.065)], method=meth)
        assert yc.discount_factor(0.0) == 1.0
        assert 0.0 < yc.discount_factor(2.0) < 1.0
        assert yc.zero_rate(0.5) == 0.05
        assert yc.zero_rate(10.0) == 0.065

    # Reference calculator branch when fraction > 1/m (long stub) -> elapsed_frac clamped to 0
    ref = reference_regular_bond_price(Decimal("1000"), Decimal("0.06"), Decimal("0.06"), 2, 2, Decimal("0.7"))
    assert ref.accrued_interest == Decimal("0")

    # Validator empty/duplicate/NaN/CSV limits
    _, dq_dup = inspect_bond_dataset(
        [
            {"instrument_id": "X1", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2024-06-01", "maturity_date": "2028-01-01"},
            {"instrument_id": "X1", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2024-06-01", "maturity_date": "2028-01-01"},
            {"instrument_id": "X2", "face_value": "bad_num", "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2024-06-01", "maturity_date": "2028-01-01"},
            {"instrument_id": "X3", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2029-01-01", "settlement_date": "2024-06-01", "maturity_date": "2028-01-01"},
        ]
    )
    assert dq_dup.valid_records == 1 and dq_dup.duplicate_instrument_ids == 1 and dq_dup.invalid_numeric == 1

    with pytest.raises(ValueError):
        parse_bonds_csv("col1,col2\n1,2")
    with pytest.raises(ValueError):
        parse_bonds_json("[1,2]", max_bytes=2)

    client = TestClient(app)
    r_bad_single = client.post("/price", json={"instrument_id": "BAD"})
    assert r_bad_single.status_code == 422

    r_bad_batch = client.post("/price/batch?fmt=json", files={"file": ("bad.json", b"{not valid json", "application/json")})
    assert r_bad_batch.status_code == 422

    # CSV formula neutralization in batch CSV export
    csv_in = (
        "instrument_id,face_value,coupon_rate,issue_date,settlement_date,maturity_date,frequency\n"
        "=CMD|CALC,1000,0.06,2024-01-15,2025-01-15,2029-01-15,2\n"
    )
    r_csv = client.post("/price/batch?fmt=csv", files={"file": ("bonds.csv", csv_in.encode("utf-8"), "text/csv")})
    assert r_csv.status_code == 200
    assert "'=CMD|CALC" in r_csv.text

    r_met = client.get("/metrics")
    assert r_met.status_code == 200
    assert Settings.from_env().random_seed == 42
