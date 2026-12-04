"""Reproducible synthetic bond portfolio generator for BondPrecision."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from src.domain.models import (
    BondTermSheet,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    StubType,
)


def generate_synthetic_bonds(count: int, seed: int = 42) -> list[BondTermSheet]:
    """Generate deterministic, valid synthetic fixed-rate and zero-coupon bonds."""
    rng = random.Random(seed)
    freqs = [CouponFrequency.ANNUAL, CouponFrequency.SEMI_ANNUAL, CouponFrequency.QUARTERLY, CouponFrequency.ZERO]
    dcs = [
        DayCountConvention.ACT_ACT_ICMA,
        DayCountConvention.ACT_ACT_ISDA,
        DayCountConvention.ACT_360,
        DayCountConvention.ACT_365_FIXED,
        DayCountConvention.THIRTY_360_US,
        DayCountConvention.THIRTY_E_360,
    ]
    bdcs = [BusinessDayConvention.UNADJUSTED, BusinessDayConvention.MODIFIED_FOLLOWING, BusinessDayConvention.FOLLOWING]
    cals = ["NONE", "IN_RBI", "US_SIFMA", "TARGET"]

    bonds: list[BondTermSheet] = []
    base_issue = date(2022, 1, 15)
    for i in range(count):
        freq = rng.choice(freqs)
        dc = rng.choice(dcs)
        bdc = rng.choice(bdcs)
        cal = rng.choice(cals)
        issue = base_issue + timedelta(days=rng.randint(0, 720))
        settle = issue + timedelta(days=rng.randint(30, 500))
        mat_years = rng.randint(2, 12)
        maturity = date(settle.year + mat_years, settle.month, min(settle.day, 28))
        face = str(rng.choice([100, 1000, 10000, 100000]))
        cpn = "0.0" if freq == CouponFrequency.ZERO else f"{rng.uniform(0.02, 0.11):.4f}"
        ytm = round(rng.uniform(0.015, 0.13), 5)

        bonds.append(
            BondTermSheet(
                instrument_id=f"SYN-BOND-{i:06d}",
                face_value=face,  # type: ignore[arg-type]
                coupon_rate=cpn,  # type: ignore[arg-type]
                issue_date=issue,
                settlement_date=settle,
                maturity_date=maturity,
                frequency=freq,
                day_count=dc,
                business_day_convention=bdc,
                calendar_id=cal,
                stub_type=StubType.NONE,
                yield_to_maturity=ytm,
            )
        )
    return bonds


def save_sample_bonds(base_dir: Path) -> None:
    sample_dir = base_dir / "data" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    bonds = generate_synthetic_bonds(count=200, seed=42)
    payload = [b.model_dump(mode="json") for b in bonds]
    (sample_dir / "sample_bonds.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    save_sample_bonds(Path(__file__).resolve().parent.parent)
