"""Scenario shocks, price-yield profiles, and demand elasticity sensitivity."""

from __future__ import annotations

from typing import Any

from src.domain.models import BondTermSheet
from src.engine.pricing import price_bond


def run_yield_shock_scenarios(
    bond: BondTermSheet,
    shocks_bps: tuple[int, ...] = (-200, -100, -50, -25, 0, 25, 50, 100, 200),
) -> list[dict[str, Any]]:
    """Evaluate clean/dirty price, DV01, duration, and demand quantity across yield shocks."""
    base_ytm = bond.yield_to_maturity if bond.yield_to_maturity is not None else price_bond(bond).yield_to_maturity
    base_res = price_bond(bond.model_copy(update={"yield_to_maturity": base_ytm, "market_clean_price": None}))
    base_clean = float(base_res.clean_price)

    rows: list[dict[str, Any]] = []
    for bps in shocks_bps:
        y_shocked = max(-0.90, base_ytm + bps / 10_000.0)
        shocked_bond = bond.model_copy(update={"yield_to_maturity": y_shocked, "market_clean_price": None})
        res = price_bond(shocked_bond)
        p_clean = float(res.clean_price)
        pct_change = ((p_clean - base_clean) / base_clean * 100.0) if base_clean > 0 else 0.0
        rows.append(
            {
                "shock_bps": bps,
                "yield_to_maturity_pct": round(y_shocked * 100.0, 4),
                "clean_price": float(res.clean_price),
                "dirty_price": float(res.dirty_price),
                "price_change_pct": round(pct_change, 4),
                "modified_duration": res.modified_duration,
                "convexity": res.convexity,
                "dv01": res.dv01,
                "demand_quantity": res.demand_quantity_at_price,
            }
        )
    return rows
