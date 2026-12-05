"""Validation for market event streams and strategy configuration."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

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


def validate_event_stream(events: Iterable[Any]) -> None:
    """Validate monotonic non-negative tick timestamps and sane market parameters."""
    prev_tick = -1
    for ev in events:
        if not isinstance(ev.tick, int) or ev.tick < 0:
            raise ValueError(f"Invalid tick timestamp: {ev.tick}")
        if ev.tick <= prev_tick:
            raise ValueError(f"Out-of-order or duplicate tick timestamp: {ev.tick} <= {prev_tick}")
        prev_tick = ev.tick
        if not math.isfinite(ev.fundamental_price) or ev.fundamental_price <= 0.0:
            raise ValueError(f"Invalid fundamental_price={ev.fundamental_price} at tick {ev.tick}")
        if ev.background_bid_depth < 0 or ev.background_ask_depth < 0:
            raise ValueError(f"Negative background depth at tick {ev.tick}")
        for _, _, qty, _ in ev.taker_arrivals:
            if qty <= 0:
                raise ValueError(f"Invalid non-positive taker arrival quantity={qty} at tick {ev.tick}")
