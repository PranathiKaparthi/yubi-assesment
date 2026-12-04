"""Validation for market event streams and strategy configuration."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from src.domain.models import RiskConfig


@dataclass
class MarketDataQualityReport:
    total_ticks: int
    valid_ticks: int
    invalid_ticks: int
    toxic_events: int
    liquidity_withdrawal_ticks: int
    shock_gap_ticks: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_ticks": self.total_ticks,
            "valid_ticks": self.valid_ticks,
            "invalid_ticks": self.invalid_ticks,
            "toxic_events": self.toxic_events,
            "liquidity_withdrawal_ticks": self.liquidity_withdrawal_ticks,
            "shock_gap_ticks": self.shock_gap_ticks,
            "completeness_pct": round((self.valid_ticks / max(self.total_ticks, 1)) * 100.0, 4),
        }


def validate_risk_config(cfg: RiskConfig) -> None:
    if cfg.max_abs_inventory <= 0 or cfg.max_order_size <= 0 or cfg.max_loss_limit <= 0:
        raise ValueError("Risk limits must be strictly positive.")
    if not math.isfinite(cfg.max_loss_limit):
        raise ValueError("max_loss_limit must be finite.")
