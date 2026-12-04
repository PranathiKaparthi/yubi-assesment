"""System invariant tests across generated bonds and negative/extreme yields."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from data.generator import generate_synthetic_bonds
from src.domain.models import BondTermSheet, CouponFrequency
from src.engine.pricing import price_bond
from src.invariants.verifier import verify_batch_invariants


def test_invariants_across_100_random_bonds() -> None:
    bonds = generate_synthetic_bonds(count=100, seed=123)
    results = [price_bond(b) for b in bonds]
    summary = verify_batch_invariants(results)
    assert summary["invariant_violations"] == 0
    # Deterministic identical rerun
    results_2 = [price_bond(b) for b in bonds]
    assert [r.dirty_price for r in results] == [r.dirty_price for r in results_2]


def test_negative_near_zero_and_settlement_at_maturity() -> None:
    for y in (-0.015, 1e-6, 0.85):
        b = BondTermSheet(
            instrument_id=f"Y-{y}",
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.05"),
            issue_date=date(2024, 1, 1),
            settlement_date=date(2025, 3, 1),
            maturity_date=date(2028, 1, 1),
            frequency=CouponFrequency.SEMI_ANNUAL,
            yield_to_maturity=y,
        )
        res = price_bond(b)
        assert all(ic.passed for ic in res.invariant_checks)
        assert res.dirty_price > Decimal("0")

    at_mat = BondTermSheet(
        instrument_id="AT-MAT",
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.05"),
        issue_date=date(2024, 1, 1),
        settlement_date=date(2028, 1, 1),
        maturity_date=date(2028, 1, 1),
        frequency=CouponFrequency.ANNUAL,
        yield_to_maturity=0.05,
    )
    res_m = price_bond(at_mat)
    assert res_m.accrued_interest == Decimal("0.00000000")
    assert all(ic.passed for ic in res_m.invariant_checks)
