"""Independent high-precision Decimal (50-digit) reference bond pricing calculator.

Implemented completely independently of src/engine/pricing.py for mathematical
cross-validation of regular bonds, zero-coupon bonds, and YTM root-finding.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext


@dataclass(frozen=True)
class ReferencePricingOutput:
    dirty_price: Decimal
    accrued_interest: Decimal
    clean_price: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal


def reference_regular_bond_price(
    face_value: Decimal,
    annual_coupon_rate: Decimal,
    annual_yield: Decimal,
    frequency: int,
    periods_remaining: int,
    fraction_to_next_coupon: Decimal,
) -> ReferencePricingOutput:
    """Closed-form Decimal summation over remaining cash flows with 50-digit arithmetic."""
    with localcontext() as ctx:
        ctx.prec = 50
        if frequency == 0:
            # Zero-coupon bond with annual compounding (1 + y)^(-t)
            t = fraction_to_next_coupon
            base = Decimal("1") + annual_yield
            # Use exp/ln via Decimal
            df = (-t * base.ln()).exp()
            dirty = face_value * df
            mac = t
            mod = mac / base
            conv = t * (t + Decimal("1")) / (base * base)
            dv01 = mod * dirty * Decimal("0.0001")
            return ReferencePricingOutput(
                dirty_price=dirty,
                accrued_interest=Decimal("0"),
                clean_price=dirty,
                macaulay_duration=mac,
                modified_duration=mod,
                convexity=conv,
                dv01=dv01,
            )

        m = Decimal(frequency)
        cpn = face_value * annual_coupon_rate / m
        base = Decimal("1") + annual_yield / m
        dirty = Decimal("0")
        weighted_t = Decimal("0")
        conv_num = Decimal("0")

        for k in range(periods_remaining):
            t_k = fraction_to_next_coupon + Decimal(k) / m
            cf_k = cpn + (face_value if k == periods_remaining - 1 else Decimal("0"))
            exponent = -m * t_k
            df_k = (exponent * base.ln()).exp()
            pv_k = cf_k * df_k
            dirty += pv_k
            weighted_t += t_k * pv_k
            conv_num += t_k * (t_k + Decimal("1") / m) * pv_k

        elapsed_frac = (Decimal("1") / m) - fraction_to_next_coupon
        if elapsed_frac < Decimal("0"):
            elapsed_frac = Decimal("0")
        accrued = face_value * annual_coupon_rate * elapsed_frac
        clean = dirty - accrued
        mac = weighted_t / dirty if dirty > 0 else Decimal("0")
        mod = mac / base
        conv = conv_num / (dirty * base * base) if dirty > 0 else Decimal("0")
        dv01 = mod * dirty * Decimal("0.0001")
        return ReferencePricingOutput(
            dirty_price=dirty,
            accrued_interest=accrued,
            clean_price=clean,
            macaulay_duration=mac,
            modified_duration=mod,
            convexity=conv,
            dv01=dv01,
        )


def reference_solve_ytm_bisection(
    face_value: Decimal,
    annual_coupon_rate: Decimal,
    target_dirty_price: Decimal,
    frequency: int,
    periods_remaining: int,
    fraction_to_next_coupon: Decimal,
    tol: Decimal = Decimal("1e-13"),
) -> Decimal:
    """Pure Decimal bisection YTM solver independent of SciPy/NumPy."""
    with localcontext() as ctx:
        ctx.prec = 50
        lo = Decimal("-0.50")
        hi = Decimal("2.00")
        for _ in range(250):
            mid = (lo + hi) / Decimal("2")
            p_mid = reference_regular_bond_price(
                face_value,
                annual_coupon_rate,
                mid,
                frequency,
                periods_remaining,
                fraction_to_next_coupon,
            ).dirty_price
            diff = p_mid - target_dirty_price
            if abs(diff) <= tol:
                return mid
            if diff > 0:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / Decimal("2")
