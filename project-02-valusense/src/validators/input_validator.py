"""Dataset validation, chronological split leakage verification, and data quality reporting."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from src.domain.models import BondObservation


@dataclass
class ValuationDataQualityReport:
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    missing_feature_cells: int = 0
    stale_quotes_count: int = 0
    chronological_leakage_free: bool = True
    issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "missing_feature_cells": self.missing_feature_cells,
            "stale_quotes_count": self.stale_quotes_count,
            "chronological_leakage_free": self.chronological_leakage_free,
            "data_completeness_pct": round(
                (self.valid_records / self.total_records * 100.0) if self.total_records else 0.0,
                4,
            ),
            "sample_issues": self.issues[:30],
        }


def validate_observation(raw: Any) -> tuple[BondObservation | None, str | None]:
    if not isinstance(raw, dict):
        return None, "MALFORMED_RECORD"
    for k in ("coupon_rate_pct", "benchmark_yield_pct", "credit_spread_bps", "bid_ask_spread_bps", "issuer_leverage", "observed_price"):
        v = raw.get(k)
        if v is not None and isinstance(v, (int, float)) and not math.isfinite(float(v)):
            return None, f"NON_FINITE_{k.upper()}"
    try:
        obs = BondObservation(**raw)
        return obs, None
    except ValidationError as exc:
        return None, str(exc)


def verify_chronological_no_leakage(
    train: list[BondObservation],
    cal: list[BondObservation],
    test: list[BondObservation],
) -> None:
    """Enforce strict temporal ordering across train -> calibration -> test splits."""
    if not train or not cal or not test:
        raise ValueError("Train, calibration, and test splits must all be non-empty.")
    max_train = max(x.observation_date for x in train)
    min_cal = min(x.observation_date for x in cal)
    max_cal = max(x.observation_date for x in cal)
    min_test = min(x.observation_date for x in test)
    if max_train >= min_cal:
        raise ValueError(f"Chronological leakage: max(train)={max_train} >= min(cal)={min_cal}")
    if max_cal >= min_test:
        raise ValueError(f"Chronological leakage: max(cal)={max_cal} >= min(test)={min_test}")


def inspect_valuation_dataset(
    raw_records: list[Any],
    stale_days_threshold: int = 14,
) -> tuple[list[BondObservation], ValuationDataQualityReport]:
    rep = ValuationDataQualityReport()
    valid: list[BondObservation] = []
    for idx, raw in enumerate(raw_records):
        rep.total_records += 1
        obs, err = validate_observation(raw)
        if obs is None:
            rep.invalid_records += 1
            rep.issues.append({"index": idx, "error": err})
            continue
        for opt_val in (obs.credit_spread_bps, obs.bid_ask_spread_bps, obs.issuer_leverage):
            if opt_val is None:
                rep.missing_feature_cells += 1
        if obs.quote_age_days > stale_days_threshold:
            rep.stale_quotes_count += 1
        valid.append(obs)
        rep.valid_records += 1
    return valid, rep
