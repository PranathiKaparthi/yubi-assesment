"""Accuracy, reconciliation, and operational performance metrics for BondPrecision."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import numpy as np

from src.domain.day_count import year_fraction
from src.domain.models import BondPricingResult, BondTermSheet
from src.engine.reference_calculator import reference_regular_bond_price, reference_solve_ytm_bisection


def compute_reference_accuracy_metrics(
    bonds: list[BondTermSheet],
    results: list[BondPricingResult],
) -> dict[str, Any]:
    """Compare regular on-coupon-date and fractional bonds against independent 50-digit Decimal reference."""
    abs_price_errs: list[float] = []
    rel_price_errs: list[float] = []
    accrued_errs: list[float] = []
    ytm_errs: list[float] = []
    dur_errs: list[float] = []
    conv_errs: list[float] = []
    cf_reconcil_errs: list[float] = []

    for b, res in zip(bonds, results):
        principal_sum = sum(cf.principal_amount for cf in res.cash_flows)
        cf_reconcil_errs.append(float(abs(principal_sum - b.face_value)))

        # Independent closed-form cross-check on level-coupon (1/m) and zero-coupon regular bonds
        has_stub = any(cf.is_stub for cf in res.cash_flows)
        is_level_cpn = b.frequency.value == 0 or b.day_count.value in ("ACT/ACT_ICMA", "30/360_US", "30E/360")
        if not has_stub and is_level_cpn and res.pricing_mode in ("YTM_FLAT", "MARKET_PRICE_TO_YTM"):
            m = int(b.frequency.value)
            future_cfs = [cf for cf in res.cash_flows if cf.accrual_end > b.settlement_date]
            if future_cfs:
                first = future_cfs[0]
                if m == 0:
                    frac_next = Decimal(
                        str(year_fraction(b.settlement_date, first.accrual_end, b.day_count, frequency=1))
                    )
                else:
                    tot_days = max(1, (first.accrual_end - first.accrual_start).days)
                    rem_days = (first.accrual_end - b.settlement_date).days
                    frac_next = Decimal(rem_days) / (Decimal(tot_days) * Decimal(m))
                ref = reference_regular_bond_price(
                    face_value=b.face_value,
                    annual_coupon_rate=b.coupon_rate,
                    annual_yield=Decimal(str(res.yield_to_maturity)),
                    frequency=m,
                    periods_remaining=len(future_cfs),
                    fraction_to_next_coupon=frac_next,
                )
                abs_err = abs(float(res.dirty_price) - float(ref.dirty_price))
                rel_err = abs_err / max(float(ref.dirty_price), 1e-12)
                abs_price_errs.append(abs_err)
                rel_price_errs.append(rel_err)
                if b.day_count.value == "ACT/ACT_ICMA" or m == 0:
                    accrued_errs.append(abs(float(res.accrued_interest) - float(ref.accrued_interest)))
                dur_errs.append(abs(res.modified_duration - float(ref.modified_duration)))
                conv_errs.append(abs(res.convexity - float(ref.convexity)))
                if m > 0:
                    ref_ytm = reference_solve_ytm_bisection(
                        b.face_value,
                        b.coupon_rate,
                        Decimal(str(res.dirty_price)),
                        m,
                        len(future_cfs),
                        frac_next,
                    )
                    ytm_errs.append(abs(res.yield_to_maturity - float(ref_ytm)))

    def _mean(vals: list[float]) -> float | None:
        return round(float(np.mean(vals)), 12) if vals else None

    def _max(vals: list[float]) -> float | None:
        return round(float(np.max(vals)), 12) if vals else None

    return {
        "reference_compared_bonds": len(abs_price_errs),
        "mean_absolute_pricing_error": _mean(abs_price_errs),
        "max_absolute_pricing_error": _max(abs_price_errs),
        "mean_relative_pricing_error": _mean(rel_price_errs),
        "max_yield_estimation_error": _max(ytm_errs),
        "max_accrued_interest_error": _max(accrued_errs),
        "max_modified_duration_error": _max(dur_errs),
        "max_convexity_error": _max(conv_errs),
        "max_cash_flow_reconciliation_error": _max(cf_reconcil_errs),
    }


def compute_operational_metrics(
    latencies_ms: list[float],
    elapsed_seconds: float,
    total_bonds: int,
    invariant_violations: int,
    peak_memory_mb: float,
    cpu_percent: float,
) -> dict[str, Any]:
    arr = np.asarray(latencies_ms, dtype=np.float64) if latencies_ms else np.asarray([], dtype=np.float64)
    safe_elapsed = max(elapsed_seconds, 1e-9)
    return {
        "total_bonds_priced": total_bonds,
        "elapsed_seconds": round(elapsed_seconds, 4),
        "throughput_bonds_per_sec": round(total_bonds / safe_elapsed, 2),
        "latency_p50_ms": round(float(np.percentile(arr, 50)), 4) if arr.size else None,
        "latency_p95_ms": round(float(np.percentile(arr, 95)), 4) if arr.size else None,
        "latency_p99_ms": round(float(np.percentile(arr, 99)), 4) if arr.size else None,
        "latency_min_ms": round(float(np.min(arr)), 4) if arr.size else None,
        "latency_max_ms": round(float(np.max(arr)), 4) if arr.size else None,
        "cpu_utilization_pct": round(cpu_percent, 2),
        "peak_memory_mb": round(peak_memory_mb, 2),
        "invariant_violations": invariant_violations,
    }
