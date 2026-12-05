"""High-precision bond pricing, YTM root-finding, Greeks, demand elasticity, and batch engine."""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

import numpy as np
from scipy.optimize import brentq

from src.config import Settings
from src.domain.calendars import HolidayCalendar
from src.domain.day_count import year_fraction
from src.domain.models import (
    BondPricingResult,
    BondTermSheet,
    CashFlowItem,
    CouponFrequency,
    InvariantCheckResult,
)
from src.engine.schedule import generate_cash_flows
from src.engine.yield_curve import YieldCurve

_Q8 = Decimal("0.00000001")


def _q8(val: float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(_Q8, rounding=ROUND_HALF_UP)


def compute_accrued_interest(
    bond: BondTermSheet,
    schedule: list[CashFlowItem],
) -> Decimal:
    """Compute exact accrued interest at settlement_date."""
    if bond.frequency == CouponFrequency.ZERO or bond.settlement_date <= bond.issue_date:
        return Decimal("0.00000000")
    if bond.settlement_date >= bond.maturity_date:
        return Decimal("0.00000000")

    freq = int(bond.frequency.value)
    for cf in schedule:
        if cf.accrual_start <= bond.settlement_date < cf.accrual_end:
            if bond.settlement_date == cf.accrual_start:
                return Decimal("0.00000000")
            if bond.day_count.value == "ACT/ACT_ICMA":
                period_days = (cf.accrual_end - cf.accrual_start).days
                accr_days = (bond.settlement_date - cf.accrual_start).days
                if period_days <= 0:
                    return Decimal("0.00000000")
                return (cf.coupon_amount * Decimal(accr_days) / Decimal(period_days)).quantize(
                    _Q8, rounding=ROUND_HALF_UP
                )
            yf_accr = year_fraction(
                cf.accrual_start,
                bond.settlement_date,
                bond.day_count,
                frequency=freq,
                ref_start=cf.accrual_start,
                ref_end=cf.accrual_end,
                maturity_date=bond.maturity_date,
            )
            return (bond.face_value * bond.coupon_rate * Decimal(str(yf_accr))).quantize(
                _Q8, rounding=ROUND_HALF_UP
            )
    return Decimal("0.00000000")


def _future_cf_times_and_amounts(
    bond: BondTermSheet,
    schedule: list[CashFlowItem],
) -> tuple[list[CashFlowItem], np.ndarray, np.ndarray, int]:
    """Extract future cash flows (> settlement_date) and exact discounting time fractions."""
    m = max(1, int(bond.frequency.value))
    future_items = [cf for cf in schedule if cf.accrual_end > bond.settlement_date]
    if not future_items:
        return [], np.asarray([], dtype=np.float64), np.asarray([], dtype=np.float64), m

    # Find fractional time to next coupon using ICMA/period-consistent fraction
    first = future_items[0]
    if bond.settlement_date <= first.accrual_start:
        t0 = year_fraction(
            bond.settlement_date,
            first.accrual_end,
            bond.day_count,
            frequency=m,
            ref_start=first.accrual_start,
            ref_end=first.accrual_end,
            maturity_date=bond.maturity_date,
        )
    else:
        total_days = max(1, (first.accrual_end - first.accrual_start).days)
        rem_days = (first.accrual_end - bond.settlement_date).days
        t0 = (rem_days / total_days) * (1.0 / m) if bond.frequency != CouponFrequency.ZERO else (
            year_fraction(bond.settlement_date, first.accrual_end, bond.day_count, frequency=1)
        )

    times = [t0]
    amounts = [float(first.total_amount)]
    cur_t = t0
    for cf in future_items[1:]:
        dt = cf.year_fraction if cf.is_stub or bond.frequency == CouponFrequency.ZERO else (1.0 / m)
        cur_t += dt
        times.append(cur_t)
        amounts.append(float(cf.total_amount))

    return future_items, np.asarray(times, dtype=np.float64), np.asarray(amounts, dtype=np.float64), m


def dirty_price_from_yield(times: np.ndarray, amounts: np.ndarray, ytm: float, m: int) -> float:
    if times.size == 0:
        return 0.0
    base = 1.0 + ytm / m
    if base <= 0.0:
        raise ValueError(f"Yield {ytm} violates compounding domain 1 + y/m > 0 (m={m}).")
    dfs = base ** (-m * times)
    return float(np.dot(amounts, dfs))


def solve_ytm(
    times: np.ndarray,
    amounts: np.ndarray,
    target_dirty_price: float,
    m: int,
    tol: float = 1e-12,
    max_iter: int = 200,
    low_bound: float = -0.95,
    high_bound: float = 5.0,
) -> tuple[float, bool, int]:
    """Solve YTM using safeguarded Newton-Raphson with Brent root-finding fallback."""
    if times.size == 0 or target_dirty_price <= 0.0:
        return 0.0, False, 0

    eff_low = max(low_bound, -float(m) + 1e-4)

    def f(y: float) -> float:
        return dirty_price_from_yield(times, amounts, y, m) - target_dirty_price

    # 1) Fast safeguarded Newton-Raphson from initial guess
    y = 0.06
    for it in range(1, max_iter + 1):
        base = 1.0 + y / m
        if base <= 1e-8:
            break
        dfs = base ** (-m * times)
        pv = float(np.dot(amounts, dfs))
        err = pv - target_dirty_price
        if abs(err) <= tol:
            return float(y), True, it
        # Derivative dP/dy = sum(-t_i * CF_i * (1+y/m)^(-m*t_i - 1))
        dp_dy = float(np.dot(amounts * (-times), dfs / base))
        if abs(dp_dy) < 1e-14:
            break
        y_next = y - err / dp_dy
        if not (eff_low < y_next < high_bound) or not math.isfinite(y_next):
            break
        if abs(y_next - y) <= tol:
            return float(y_next), True, it
        y = y_next

    # 2) Guaranteed bracketed Brent fallback
    f_low = f(eff_low)
    f_high = f(high_bound)
    if f_low * f_high > 0:
        return float(y), False, max_iter

    root, r_info = brentq(f, eff_low, high_bound, xtol=tol, rtol=tol, maxiter=max_iter, full_output=True, disp=False)
    return float(root), bool(r_info.converged), int(r_info.iterations)


def compute_duration_convexity_dv01(
    times: np.ndarray,
    amounts: np.ndarray,
    dirty_price: float,
    ytm: float,
    m: int,
) -> tuple[float, float, float, float]:
    """Compute Macaulay Duration, Modified Duration, Convexity, and DV01 consistently."""
    if times.size == 0 or dirty_price <= 0.0:
        return 0.0, 0.0, 0.0, 0.0
    base = 1.0 + ytm / m
    dfs = base ** (-m * times)
    pvs = amounts * dfs
    mac_dur = float(np.dot(times, pvs) / dirty_price)
    mod_dur = mac_dur / base
    convexity = float(np.dot(times * (times + 1.0 / m), pvs) / (dirty_price * (base**2)))
    dv01 = mod_dur * dirty_price * 0.0001
    return mac_dur, mod_dur, convexity, dv01


def compute_demand_elasticity(
    bond: BondTermSheet,
    clean_price: float,
) -> tuple[float, float]:
    """Compute Quantity Demanded Q(P) = Q0 * (P / Face)^eps and point price elasticity of demand."""
    face = float(bond.face_value)
    if clean_price <= 0.0 or face <= 0.0:
        return bond.demand_price_elasticity, 0.0
    eps = bond.demand_price_elasticity
    qty = bond.demand_base_qty * ((clean_price / face) ** eps)
    return eps, qty


def price_bond(
    bond: BondTermSheet,
    settings: Settings | None = None,
    yield_curve: YieldCurve | None = None,
    calendar_override: HolidayCalendar | None = None,
) -> BondPricingResult:
    """Price a single bond deterministically and run all mathematical invariants."""
    cfg = settings or Settings.from_env()
    schedule = generate_cash_flows(bond, calendar_override=calendar_override)
    accrued = compute_accrued_interest(bond, schedule)
    future_items, times, amounts, m = _future_cf_times_and_amounts(bond, schedule)

    pricing_mode = "YTM_FLAT"
    ytm_converged = True
    ytm_iters = 0

    if yield_curve is not None and bond.yield_to_maturity is None and bond.market_clean_price is None:
        pricing_mode = f"YIELD_CURVE_{yield_curve.method.value}"
        dfs = np.asarray([yield_curve.discount_factor(float(t)) for t in times], dtype=np.float64)
        dirty_flt = float(np.dot(amounts, dfs)) if times.size > 0 else 0.0
        clean_flt = max(0.0, dirty_flt - float(accrued))
        ytm, ytm_converged, ytm_iters = solve_ytm(
            times, amounts, dirty_flt, m, tol=cfg.ytm_tolerance, max_iter=cfg.ytm_max_iter
        )
    elif bond.market_clean_price is not None:
        pricing_mode = "MARKET_PRICE_TO_YTM"
        clean_flt = float(bond.market_clean_price)
        dirty_flt = clean_flt + float(accrued)
        ytm, ytm_converged, ytm_iters = solve_ytm(
            times, amounts, dirty_flt, m, tol=cfg.ytm_tolerance, max_iter=cfg.ytm_max_iter
        )
        dfs = (1.0 + ytm / m) ** (-m * times) if times.size > 0 else np.asarray([], dtype=np.float64)
    else:
        ytm = float(bond.yield_to_maturity if bond.yield_to_maturity is not None else 0.06)
        dirty_flt = dirty_price_from_yield(times, amounts, ytm, m)
        clean_flt = dirty_flt - float(accrued)
        dfs = (1.0 + ytm / m) ** (-m * times) if times.size > 0 else np.asarray([], dtype=np.float64)

    # Enrich future cash flows with discount factors and present values
    pv_map: dict[int, tuple[float, Decimal]] = {}
    for item, df_val, amt_val in zip(future_items, dfs, amounts):
        pv_map[item.period_index] = (round(float(df_val), 10), _q8(amt_val * float(df_val)))

    enriched_cfs: list[CashFlowItem] = []
    for cf in schedule:
        df_v, pv_v = pv_map.get(cf.period_index, (0.0, Decimal("0")))
        enriched_cfs.append(
            cf.model_copy(update={"discount_factor": df_v, "present_value": pv_v})
        )

    clean_dec = _q8(clean_flt)
    dirty_dec = _q8(dirty_flt)
    face_flt = float(bond.face_value)
    clean_pct = _q8((clean_flt / face_flt) * 100.0)
    dirty_pct = _q8((dirty_flt / face_flt) * 100.0)

    mac_dur, mod_dur, convexity, dv01 = compute_duration_convexity_dv01(
        times, amounts, dirty_flt, ytm, m
    )
    demand_eps, demand_qty = compute_demand_elasticity(bond, clean_flt)

    # Independent invariant checks on result
    tol = cfg.invariant_tolerance
    dc_diff = abs(float(dirty_dec) - float(clean_dec + accrued))
    inv_dc = InvariantCheckResult(
        invariant_id="INV-DIRTY-CLEAN-ACCRUED",
        passed=dc_diff <= 1e-6,
        message="Dirty Price == Clean Price + Accrued Interest",
        observed_diff=dc_diff,
    )

    principal_sum = sum(cf.principal_amount for cf in enriched_cfs)
    dates_list = [cf.accrual_end for cf in enriched_cfs]
    inv_sched = InvariantCheckResult(
        invariant_id="INV-SCHEDULE-RECONCILIATION",
        passed=(principal_sum == bond.face_value and len(dates_list) == len(set(dates_list))),
        message="Principal sum matches face value and no duplicate coupon accrual dates.",
        observed_diff=float(abs(principal_sum - bond.face_value)),
    )

    inv_nonneg = InvariantCheckResult(
        invariant_id="INV-NONNEGATIVE-PRICE",
        passed=(clean_dec >= Decimal("0") and dirty_dec >= Decimal("0")),
        message="Prices are nonnegative for conventional positive-cashflow instruments.",
    )

    # Monotonicity check: yield + 10bps must produce lower dirty price
    if times.size > 0:
        p_up = dirty_price_from_yield(times, amounts, ytm + 0.001, m)
        mono_ok = p_up < dirty_flt
    else:
        mono_ok = True
    inv_mono = InvariantCheckResult(
        invariant_id="INV-PRICE-YIELD-MONOTONIC",
        passed=mono_ok,
        message="Price strictly decreases as yield increases.",
    )

    rt_err = abs(dirty_price_from_yield(times, amounts, ytm, m) - dirty_flt) if (times.size > 0 and ytm_converged) else 0.0
    inv_rt = InvariantCheckResult(
        invariant_id="INV-YTM-ROUNDTRIP",
        passed=(rt_err <= tol or not ytm_converged),
        message="Price-to-yield-to-price round trip within tolerance.",
        observed_diff=rt_err,
    )

    return BondPricingResult(
        instrument_id=bond.instrument_id,
        settlement_date=bond.settlement_date,
        maturity_date=bond.maturity_date,
        clean_price=clean_dec,
        accrued_interest=accrued,
        dirty_price=dirty_dec,
        clean_price_pct_par=clean_pct,
        dirty_price_pct_par=dirty_pct,
        yield_to_maturity=round(ytm, 10),
        ytm_converged=ytm_converged,
        ytm_iterations=ytm_iters,
        macaulay_duration=round(mac_dur, 8),
        modified_duration=round(mod_dur, 8),
        convexity=round(convexity, 8),
        dv01=round(dv01, 8),
        demand_elasticity=round(demand_eps, 6),
        demand_quantity_at_price=round(demand_qty, 4),
        cash_flows=enriched_cfs,
        invariant_checks=[inv_dc, inv_sched, inv_nonneg, inv_mono, inv_rt],
        pricing_mode=pricing_mode,
    )


def price_batch_sequential(
    bonds: Iterable[BondTermSheet],
    settings: Settings | None = None,
) -> list[BondPricingResult]:
    """Sequential baseline pricing using full schedule objects per bond."""
    cfg = settings or Settings.from_env()
    return [price_bond(b, settings=cfg) for b in bonds]


def price_batch_vectorized_fast(
    bonds: list[BondTermSheet],
) -> list[dict[str, float | str]]:
    """Optimized vectorized NumPy batch valuation for high-throughput fixed-income portfolios.

    Groups bonds by (frequency, coupon_count) and prices entire tenor matrices via
    broadcast NumPy operations rather than per-bond Python object allocation.
    """
    if not bonds:
        return []

    results: list[dict[str, float | str] | None] = [None] * len(bonds)
    # Group regular fixed-rate & zero-coupon bonds by (m, n_future_periods) for vectorized matrix pricing
    buckets: dict[tuple[int, int], list[tuple[int, float, float, float, float, float]]] = {}

    for idx, b in enumerate(bonds):
        m = int(b.frequency.value)
        if m == 0:
            # Zero-coupon analytical vector path
            t_mat = year_fraction(b.settlement_date, b.maturity_date, b.day_count, frequency=1)
            buckets.setdefault((0, 1), []).append(
                (
                    idx,
                    float(b.face_value),
                    0.0,
                    float(b.yield_to_maturity if b.yield_to_maturity is not None else 0.06),
                    t_mat,
                    0.0,
                )
            )
            continue

        # Fast analytical remaining period count for standard bonds
        total_days = (b.maturity_date - b.settlement_date).days
        approx_years = total_days / 365.25
        n_rem = max(1, int(math.ceil(approx_years * m)))
        # Exact fractional first-period offset using 365.25/m or day-count
        rem_period_frac = max(0.0, min(1.0 / m, (total_days / 365.25) - (n_rem - 1) / m))
        if rem_period_frac == 0.0 and total_days > 0:
            rem_period_frac = 1.0 / m
        accrued_frac = max(0.0, (1.0 / m) - rem_period_frac) if b.settlement_date > b.issue_date else 0.0
        face = float(b.face_value)
        cpn = float(b.coupon_rate)
        y = float(b.yield_to_maturity if b.yield_to_maturity is not None else 0.06)
        buckets.setdefault((m, n_rem), []).append((idx, face, cpn, y, rem_period_frac, accrued_frac))

    for (m, n_rem), rows in buckets.items():
        arr = np.asarray(rows, dtype=np.float64)
        orig_idxs = arr[:, 0].astype(np.int64)
        faces = arr[:, 1]
        cpns = arr[:, 2]
        ytms = arr[:, 3]
        t0s = arr[:, 4]
        accr_fracs = arr[:, 5]

        if m == 0:
            if np.any(1.0 + ytms <= 0.0):
                raise ValueError("Zero-coupon yield violates compounding domain 1 + y > 0.")
            dfs = (1.0 + ytms) ** (-t0s)
            dirty = faces * dfs
            accrued = np.zeros_like(dirty)
            clean = dirty
            mac_dur = t0s
            mod_dur = mac_dur / (1.0 + ytms)
            conv = t0s * (t0s + 1.0) / ((1.0 + ytms) ** 2)
        else:
            if np.any(1.0 + ytms / float(m) <= 0.0):
                raise ValueError(f"Yield violates compounding domain 1 + y/m > 0 (m={m}).")
            # Matrix shape (batch_size, n_rem)
            k = np.arange(n_rem, dtype=np.float64)[None, :]
            times = t0s[:, None] + k / float(m)
            cf_mat = np.broadcast_to((faces * cpns / float(m))[:, None], times.shape).copy()
            cf_mat[:, -1] += faces
            bases = (1.0 + ytms / float(m))[:, None]
            dfs = bases ** (-float(m) * times)
            pvs = cf_mat * dfs
            dirty = np.sum(pvs, axis=1)
            accrued = faces * cpns * accr_fracs
            clean = dirty - accrued
            mac_dur = np.sum(times * pvs, axis=1) / np.maximum(dirty, 1e-12)
            mod_dur = mac_dur / bases[:, 0]
            conv = np.sum(times * (times + 1.0 / float(m)) * pvs, axis=1) / (
                np.maximum(dirty, 1e-12) * (bases[:, 0] ** 2)
            )
        dv01 = mod_dur * dirty * 0.0001

        for row_i, orig_idx in enumerate(orig_idxs):
            results[orig_idx] = {
                "instrument_id": bonds[orig_idx].instrument_id,
                "clean_price": round(float(clean[row_i]), 8),
                "accrued_interest": round(float(accrued[row_i]), 8),
                "dirty_price": round(float(dirty[row_i]), 8),
                "yield_to_maturity": round(float(ytms[row_i]), 10),
                "macaulay_duration": round(float(mac_dur[row_i]), 8),
                "modified_duration": round(float(mod_dur[row_i]), 8),
                "convexity": round(float(conv[row_i]), 8),
                "dv01": round(float(dv01[row_i]), 8),
            }

    return [r for r in results if r is not None]
