"""Aggregate invariant verifier across MarketShield simulation runs."""

from __future__ import annotations

from typing import Any

from src.engine.adversarial_sim import SimulationRunResult


def verify_all_strategy_invariants(runs: list[SimulationRunResult]) -> dict[str, Any]:
    total_inv_violations = sum(int(r.invariant_summary["invariant_violations"]) for r in runs)
    return {
        "strategies_checked": [r.mode.value for r in runs],
        "total_invariant_violations": total_inv_violations,
        "per_strategy": {r.mode.value: r.invariant_summary for r in runs},
    }
