"""Typed fixed-income term-sheet and pricing result models."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DayCountConvention(str, Enum):
    ACT_ACT_ICMA = "ACT/ACT_ICMA"
    ACT_ACT_ISDA = "ACT/ACT_ISDA"
    ACT_360 = "ACT/360"
    ACT_365_FIXED = "ACT/365_FIXED"
    THIRTY_360_US = "30/360_US"
    THIRTY_E_360 = "30E/360"
    THIRTY_E_360_ISDA = "30E/360_ISDA"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "UNADJUSTED"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


class StubType(str, Enum):
    NONE = "NONE"
    SHORT_FRONT = "SHORT_FRONT"
    LONG_FRONT = "LONG_FRONT"
    SHORT_BACK = "SHORT_BACK"
    LONG_BACK = "LONG_BACK"


class CouponFrequency(int, Enum):
    ZERO = 0
    ANNUAL = 1
    SEMI_ANNUAL = 2
    QUARTERLY = 4
    MONTHLY = 12


class InterpolationMethod(str, Enum):
    LINEAR = "LINEAR"
    LOG_LINEAR_DF = "LOG_LINEAR_DF"
    NATURAL_CUBIC_SPLINE = "NATURAL_CUBIC_SPLINE"


class BondTermSheet(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument_id: str = Field(min_length=1, max_length=64)
    face_value: Decimal = Field(gt=Decimal("0"), le=Decimal("1000000000000"))
    coupon_rate: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))  # decimal, e.g. 0.065 = 6.5%
    issue_date: date
    settlement_date: date
    maturity_date: date
    frequency: CouponFrequency = CouponFrequency.SEMI_ANNUAL
    day_count: DayCountConvention = DayCountConvention.ACT_ACT_ICMA
    business_day_convention: BusinessDayConvention = BusinessDayConvention.UNADJUSTED
    calendar_id: str = "NONE"
    stub_type: StubType = StubType.NONE
    first_coupon_date: date | None = None
    penultimate_coupon_date: date | None = None
    yield_to_maturity: float | None = Field(default=None, gt=-0.99, lt=5.0)
    market_clean_price: Decimal | None = Field(default=None, gt=Decimal("0"))
    # Demand elasticity parameters (clearly distinct from interest-rate sensitivity / duration)
    demand_base_qty: float = Field(default=1000.0, gt=0.0)
    demand_price_elasticity: float = Field(default=-1.25, le=0.0, ge=-20.0)
    currency: str = Field(default="INR", min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_dates_and_coupon(self) -> "BondTermSheet":
        if self.issue_date > self.settlement_date:
            raise ValueError("issue_date cannot be after settlement_date.")
        if self.settlement_date > self.maturity_date:
            raise ValueError("settlement_date cannot be after maturity_date.")
        if self.issue_date >= self.maturity_date:
            raise ValueError("issue_date must precede maturity_date.")
        if self.frequency == CouponFrequency.ZERO and self.coupon_rate != Decimal("0"):
            raise ValueError("Zero-coupon bond must have coupon_rate == 0.")
        if self.first_coupon_date is not None:
            if not (self.issue_date < self.first_coupon_date <= self.maturity_date):
                raise ValueError("first_coupon_date must lie in (issue_date, maturity_date].")
        if self.penultimate_coupon_date is not None:
            if not (self.issue_date <= self.penultimate_coupon_date < self.maturity_date):
                raise ValueError("penultimate_coupon_date must lie in [issue_date, maturity_date).")
        return self


class CashFlowItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    period_index: int
    accrual_start: date
    accrual_end: date
    unadjusted_payment_date: date
    payment_date: date
    year_fraction: float
    coupon_amount: Decimal
    principal_amount: Decimal
    total_amount: Decimal
    is_stub: bool = False
    discount_factor: float = 1.0
    present_value: Decimal = Decimal("0")


class InvariantCheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    invariant_id: str
    passed: bool
    message: str
    observed_diff: float | None = None


class BondPricingResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument_id: str
    settlement_date: date
    maturity_date: date
    clean_price: Decimal
    accrued_interest: Decimal
    dirty_price: Decimal
    clean_price_pct_par: Decimal
    dirty_price_pct_par: Decimal
    yield_to_maturity: float
    ytm_converged: bool
    ytm_iterations: int
    macaulay_duration: float
    modified_duration: float
    convexity: float
    dv01: float
    demand_elasticity: float
    demand_quantity_at_price: float
    cash_flows: list[CashFlowItem]
    invariant_checks: list[InvariantCheckResult]
    pricing_mode: str = "YTM_FLAT"
