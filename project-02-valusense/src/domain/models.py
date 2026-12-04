"""Typed domain models for illiquid fixed-income instruments and conformal predictions."""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreditRating(str, Enum):
    AAA = "AAA"
    AA = "AA"
    A = "A"
    BBB = "BBB"
    BB = "BB"
    B = "B"
    CCC = "CCC"


RATING_SCORE: dict[CreditRating, float] = {
    CreditRating.AAA: 1.0,
    CreditRating.AA: 2.0,
    CreditRating.A: 3.0,
    CreditRating.BBB: 4.0,
    CreditRating.BB: 5.0,
    CreditRating.B: 6.0,
    CreditRating.CCC: 7.0,
}


class BondObservation(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument_id: str = Field(min_length=1, max_length=64)
    issuer_id: str = Field(min_length=1, max_length=64)
    sector: str = Field(min_length=1, max_length=32)
    observation_date: date
    maturity_date: date
    coupon_rate_pct: float = Field(ge=0.0, le=30.0)
    credit_rating: CreditRating
    benchmark_yield_pct: float = Field(ge=-2.0, le=25.0)
    credit_spread_bps: float | None = Field(default=None, ge=0.0, le=5000.0)
    days_since_last_trade: int = Field(ge=0, le=3650)
    bid_ask_spread_bps: float | None = Field(default=None, ge=0.0, le=2000.0)
    issuer_leverage: float | None = Field(default=None, ge=0.0, le=20.0)
    trade_count_30d: int = Field(ge=0, le=10000)
    quote_age_days: int = Field(default=0, ge=0, le=3650)
    observed_price: float | None = Field(default=None, gt=0.0, le=500.0)
    is_shock_regime: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "BondObservation":
        if self.maturity_date <= self.observation_date:
            raise ValueError("maturity_date must be strictly after observation_date.")
        return self

    @property
    def years_to_maturity(self) -> float:
        return (self.maturity_date - self.observation_date).days / 365.25


class PredictionInterval(BaseModel):
    model_config = ConfigDict(frozen=True)

    confidence_level: float
    lower: float
    upper: float
    width: float


class ComparableAssetMatch(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument_id: str
    issuer_id: str
    sector: str
    credit_rating: str
    years_to_maturity: float
    observed_price: float
    distance: float


class InvariantCheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    invariant_id: str
    passed: bool
    message: str


class ValuationPrediction(BaseModel):
    model_config = ConfigDict(frozen=True)

    instrument_id: str
    issuer_id: str
    observation_date: date
    point_estimate: float
    baseline_estimate: float
    intervals: dict[str, PredictionInterval]  # "80%", "90%", "95%"
    mean_error_ci_95: tuple[float, float]
    comparables: list[ComparableAssetMatch]
    feature_contributions: dict[str, float]
    is_ood: bool
    ood_score: float
    unseen_issuer: bool
    stale_quote: bool
    human_review_recommended: bool
    review_reasons: list[str]
    model_version: str
    data_version: str
    invariant_checks: list[InvariantCheckResult]
