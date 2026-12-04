"""Validation for client accounts and market data snapshots (NaN/Inf/leakage guards)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from src.domain.models import ClientAccountConfig
from src.engine.market_sim import MarketDaySnapshot


@dataclass
class PortfolioDataQualityReport:
    total_accounts: int = 0
    valid_accounts: int = 0
    duplicate_account_ids: int = 0
    total_market_days: int = 0
    missing_quote_cells: int = 0
    invalid_price_cells: int = 0
    chronological_order_ok: bool = True
    issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_accounts": self.total_accounts,
            "valid_accounts": self.valid_accounts,
            "duplicate_account_ids": self.duplicate_account_ids,
            "total_market_days": self.total_market_days,
            "missing_quote_cells": self.missing_quote_cells,
            "invalid_price_cells": self.invalid_price_cells,
            "chronological_order_ok": self.chronological_order_ok,
            "sample_issues": self.issues[:30],
        }


def validate_accounts_and_market(
    accounts: list[ClientAccountConfig],
    market: list[MarketDaySnapshot],
) -> PortfolioDataQualityReport:
    rep = PortfolioDataQualityReport(
        total_accounts=len(accounts),
        total_market_days=len(market),
    )
    seen: set[str] = set()
    for acc in accounts:
        if acc.account_id in seen:
            rep.duplicate_account_ids += 1
            rep.issues.append({"account_id": acc.account_id, "issue": "DUPLICATE_ACCOUNT_ID"})
        else:
            seen.add(acc.account_id)
            rep.valid_accounts += 1

    prev_day = -1
    for snap in market:
        if snap.day_index <= prev_day:
            rep.chronological_order_ok = False
        prev_day = snap.day_index
        for ticker, px in snap.prices.items():
            if px is None:
                rep.missing_quote_cells += 1
            elif not math.isfinite(px) or px <= 0.0:
                rep.invalid_price_cells += 1
                rep.issues.append({"day_index": snap.day_index, "ticker": ticker, "issue": f"INVALID_PRICE:{px}"})
    return rep
