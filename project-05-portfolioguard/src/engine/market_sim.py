"""Chronological multi-regime synthetic market simulator (no look-ahead bias)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from src.domain.models import AssetClass, AssetSpec

ASSET_UNIVERSE: tuple[AssetSpec, ...] = (
    AssetSpec(ticker="EQ_LARGE", name="Large Cap Equity ETF", asset_class=AssetClass.EQUITY, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="EQ_TECH", name="Tech Growth Equity ETF", asset_class=AssetClass.EQUITY, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="EQ_EM", name="Emerging Markets ETF", asset_class=AssetClass.EQUITY, is_illiquid=False, liquidity_tier="MEDIUM"),
    AssetSpec(ticker="BOND_GOVT", name="Sovereign Treasury Bond", asset_class=AssetClass.FIXED_INCOME, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="BOND_CORP_IG", name="Investment Grade Corp Bond", asset_class=AssetClass.FIXED_INCOME, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="BOND_HY", name="High Yield Credit Fund", asset_class=AssetClass.FIXED_INCOME, is_illiquid=False, liquidity_tier="MEDIUM"),
    AssetSpec(ticker="GOLD_ETF", name="Gold Commodity ETF", asset_class=AssetClass.COMMODITY, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="TBILL_LIQ", name="T-Bill Liquid Reserve", asset_class=AssetClass.CASH_EQUIV, is_illiquid=False, liquidity_tier="HIGH"),
    AssetSpec(ticker="ALT_ILLIQ", name="Private Credit Illiquid Note", asset_class=AssetClass.ALTERNATIVE, is_illiquid=True, liquidity_tier="ILLIQUID"),
)

ASSET_MAP: dict[str, AssetSpec] = {a.ticker: a for a in ASSET_UNIVERSE}


@dataclass(frozen=True)
class MarketDaySnapshot:
    day_index: int
    regime: str
    prices: dict[str, float | None]  # None represents missing/halted market quote


def simulate_market_history(
    trading_days: int = 504,
    seed: int = 42,
    inject_missing_quotes: bool = True,
) -> list[MarketDaySnapshot]:
    """Generate deterministic 2-year (504 trading days) multi-regime asset prices.

    Regimes:
    - Days 0..159:   NORMAL_BULL (steady expansion)
    - Days 160..219: MARKET_CRASH (sharp equity drawdown & volatility spike)
    - Days 220..329: VOLATILE_RECOVERY (elevated vol rebound)
    - Days 330..419: FALLING_BEAR (rate-hike / credit drawdown)
    - Days 420..503: NORMAL_EXPANSION
    """
    rng = np.random.default_rng(seed)
    tickers = [a.ticker for a in ASSET_UNIVERSE]
    n_assets = len(tickers)

    # Initial prices
    prices = np.array([100.0, 120.0, 80.0, 100.0, 100.0, 95.0, 150.0, 100.0, 100.0], dtype=np.float64)
    # Daily annualized base drifts & vols
    base_mu = np.array([0.09, 0.13, 0.10, 0.045, 0.055, 0.075, 0.05, 0.04, 0.085]) / 252.0
    base_sig = np.array([0.16, 0.24, 0.22, 0.055, 0.075, 0.12, 0.14, 0.01, 0.18]) / math.sqrt(252.0)

    snapshots: list[MarketDaySnapshot] = []
    for day in range(trading_days):
        if day < 160:
            regime = "NORMAL_BULL"
            mu_adj = base_mu
            sig_adj = base_sig
        elif day < 220:
            regime = "MARKET_CRASH"
            # Sharp negative drift on equities & HY; flight to quality in govt bonds & gold
            mu_adj = np.array([-0.45, -0.60, -0.50, 0.08, -0.10, -0.25, 0.12, 0.04, -0.30]) / 252.0
            sig_adj = base_sig * np.array([2.4, 2.6, 2.5, 1.3, 1.8, 2.2, 1.5, 1.0, 2.0])
        elif day < 330:
            regime = "VOLATILE_RECOVERY"
            mu_adj = np.array([0.22, 0.28, 0.20, 0.02, 0.08, 0.12, 0.04, 0.04, 0.10]) / 252.0
            sig_adj = base_sig * 1.5
        elif day < 420:
            regime = "FALLING_BEAR"
            mu_adj = np.array([-0.14, -0.18, -0.16, -0.02, -0.05, -0.08, 0.06, 0.045, -0.10]) / 252.0
            sig_adj = base_sig * 1.4
        else:
            regime = "NORMAL_EXPANSION"
            mu_adj = base_mu
            sig_adj = base_sig

        if day > 0:
            shocks = rng.normal(0.0, 1.0, size=n_assets)
            returns = mu_adj + sig_adj * shocks
            prices = np.maximum(1.0, prices * np.exp(returns))

        price_map: dict[str, float | None] = {
            t: round(float(prices[i]), 4) for i, t in enumerate(tickers)
        }
        # Inject realistic missing quote gaps on specific days for resilience testing
        if inject_missing_quotes and day in (185, 290, 375):
            price_map["ALT_ILLIQ"] = None
            if day == 185:
                price_map["EQ_EM"] = None

        snapshots.append(MarketDaySnapshot(day_index=day, regime=regime, prices=price_map))
    return snapshots
