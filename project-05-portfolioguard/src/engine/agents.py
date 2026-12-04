"""Specialized portfolio management agents (strictly backward-looking, no look-ahead)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

import numpy as np

from src.domain.models import (
    AssetClass,
    ClientAccountConfig,
    PassiveDriftEvent,
    TradeProposal,
    TradeSide,
)
from src.engine.market_sim import ASSET_MAP, MarketDaySnapshot


@dataclass(frozen=True)
class MarketAnalysisOutput:
    day_index: int
    regime: str
    trailing_vol_by_asset: dict[str, float]
    missing_assets: tuple[str, ...]
    equity_tilt_factor: float


class MarketAnalysisAgent:
    """Computes backward-looking volatility and liquidity signals."""

    def analyze(
        self,
        history: list[MarketDaySnapshot],
        current_snapshot: MarketDaySnapshot,
    ) -> MarketAnalysisOutput:
        window = history[-21:] if len(history) >= 2 else history
        vols: dict[str, float] = {}
        missing = tuple(t for t, p in current_snapshot.prices.items() if p is None)

        for ticker in ASSET_MAP:
            series = [s.prices.get(ticker) for s in window if s.prices.get(ticker) is not None]
            if len(series) >= 3:
                arr = np.asarray(series, dtype=np.float64)
                rets = np.diff(np.log(arr))
                vols[ticker] = float(np.std(rets, ddof=1) * math.sqrt(252.0)) if rets.size > 1 else 0.10
            else:
                vols[ticker] = 0.10

        avg_eq_vol = float(np.mean([vols[t] for t in ("EQ_LARGE", "EQ_TECH", "EQ_EM")]))
        # Defensive de-risking when trailing realized equity volatility spikes
        tilt = 0.70 if avg_eq_vol > 0.28 else (0.85 if avg_eq_vol > 0.20 else 1.0)
        return MarketAnalysisOutput(
            day_index=current_snapshot.day_index,
            regime=current_snapshot.regime,
            trailing_vol_by_asset=vols,
            missing_assets=missing,
            equity_tilt_factor=tilt,
        )


class PortfolioOptimizationAgent:
    """Computes target allocation weights within client risk profile & restrictions."""

    def compute_target_weights(
        self,
        cfg: ClientAccountConfig,
        analysis: MarketAnalysisOutput,
    ) -> dict[str, float]:
        base = dict(cfg.target_weights)
        if not base:
            return {}
        adjusted: dict[str, float] = {}
        freed_weight = 0.0
        single_cap = max(0.01, cfg.max_single_asset_weight - 0.015)
        for ticker, w in base.items():
            spec = ASSET_MAP[ticker]
            if ticker in cfg.restricted_assets or (spec.is_illiquid and not cfg.allow_illiquid):
                freed_weight += w
                continue
            if spec.asset_class == AssetClass.EQUITY:
                new_w = min(w * analysis.equity_tilt_factor, single_cap)
                freed_weight += max(0.0, w - new_w)
                adjusted[ticker] = new_w
            else:
                adjusted[ticker] = min(w, single_cap)

        # Allocate defensive buffer to TBILL_LIQ / BOND_GOVT within single-asset limits
        for safe_t in ("TBILL_LIQ", "BOND_GOVT"):
            if freed_weight <= 1e-9:
                break
            if safe_t in cfg.restricted_assets:
                continue
            cur_w = adjusted.get(safe_t, 0.0)
            headroom = max(0.0, single_cap - cur_w)
            add_w = min(freed_weight, headroom)
            if add_w > 0:
                adjusted[safe_t] = cur_w + add_w
                freed_weight -= add_w

        # Ensure remaining cash floor plus a 1% operational buffer to avoid daily micro-churn
        total_invested = sum(adjusted.values())
        max_invested = max(0.0, 1.0 - cfg.min_cash_weight - 0.01)
        if total_invested > max_invested and total_invested > 0:
            scale = max_invested / total_invested
            adjusted = {k: v * scale for k, v in adjusted.items()}
        return adjusted


class RiskAssessmentAgent:
    """Detects passive limit drift caused by market price moves (distinct from trade breaches)."""

    def check_passive_drift(
        self,
        cfg: ClientAccountConfig,
        day_index: int,
        nav: float,
        cash: float,
        holdings: dict[str, Decimal],
        prices: dict[str, float | None],
        last_known_prices: dict[str, float],
    ) -> list[PassiveDriftEvent]:
        if nav <= 0.0:
            return []
        events: list[PassiveDriftEvent] = []
        eq_value = 0.0
        for ticker, qty in holdings.items():
            if qty <= 0:
                continue
            p = prices.get(ticker) or last_known_prices.get(ticker, 0.0)
            val = float(qty) * p
            w = val / nav
            if ASSET_MAP[ticker].asset_class == AssetClass.EQUITY:
                eq_value += val
            if w > cfg.max_single_asset_weight + 1e-4:
                events.append(
                    PassiveDriftEvent(
                        account_id=cfg.account_id,
                        day_index=day_index,
                        rule_code="PASSIVE_DRIFT_SINGLE_ASSET",
                        asset_or_group=ticker,
                        observed_value=round(w, 6),
                        limit_value=cfg.max_single_asset_weight,
                        remediation_proposed=True,
                    )
                )
        eq_w = eq_value / nav
        if eq_w > cfg.max_equity_weight + 1e-4:
            events.append(
                PassiveDriftEvent(
                    account_id=cfg.account_id,
                    day_index=day_index,
                    rule_code="PASSIVE_DRIFT_EQUITY_CAP",
                    asset_or_group="EQUITY",
                    observed_value=round(eq_w, 6),
                    limit_value=cfg.max_equity_weight,
                    remediation_proposed=True,
                )
            )
        cash_w = cash / nav
        if cash_w < cfg.min_cash_weight - 0.002:
            events.append(
                PassiveDriftEvent(
                    account_id=cfg.account_id,
                    day_index=day_index,
                    rule_code="PASSIVE_DRIFT_CASH_FLOOR",
                    asset_or_group="CASH",
                    observed_value=round(cash_w, 6),
                    limit_value=cfg.min_cash_weight,
                    remediation_proposed=True,
                )
            )
        return events


class RebalancingAgent:
    """Generates sell-first then buy trade proposals toward target weights."""

    def generate_proposals(
        self,
        cfg: ClientAccountConfig,
        day_index: int,
        nav: float,
        holdings: dict[str, Decimal],
        target_weights: dict[str, float],
        prices: dict[str, float | None],
        fee_bps: float = 5.0,
        drift_threshold: float = 0.025,
        force_rebalance: bool = False,
    ) -> list[TradeProposal]:
        if nav <= 0.0:
            return []
        sells: list[TradeProposal] = []
        buys: list[TradeProposal] = []

        all_tickers = sorted(set(holdings.keys()) | set(target_weights.keys()))
        seq = 0
        for ticker in all_tickers:
            px = prices.get(ticker)
            if px is None or px <= 0.0:
                continue  # Never propose trading on missing/halted quotes
            cur_qty = float(holdings.get(ticker, Decimal("0")))
            cur_val = cur_qty * px
            cur_w = cur_val / nav
            tgt_w = target_weights.get(ticker, 0.0)
            diff_w = tgt_w - cur_w

            if not force_rebalance and abs(diff_w) < drift_threshold and tgt_w > 0.0:
                continue
            if abs(diff_w) * nav < 50.0:
                continue

            seq += 1
            px_dec = Decimal(str(px))
            if diff_w < 0.0:
                sell_val = min(cur_val, abs(diff_w) * nav)
                qty = (Decimal(str(sell_val)) / px_dec).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
                qty = min(qty, holdings.get(ticker, Decimal("0")))
                if qty > Decimal("0"):
                    pid = f"PROP-{cfg.account_id}-D{day_index}-{seq}"
                    sells.append(
                        TradeProposal(
                            proposal_id=pid,
                            account_id=cfg.account_id,
                            day_index=day_index,
                            ticker=ticker,
                            side=TradeSide.SELL,
                            quantity=qty,
                            estimated_price=px_dec,
                            reason=f"Trim {ticker} from {cur_w:.2%} toward {tgt_w:.2%}",
                            idempotency_key=f"IDEM-{pid}",
                        )
                    )
            elif diff_w > 0.0:
                # Account for transaction fee buffer so post-trade cash floor holds
                buy_val = (diff_w * nav) / (1.0 + fee_bps / 10_000.0)
                qty = (Decimal(str(buy_val)) / px_dec).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
                if qty > Decimal("0"):
                    pid = f"PROP-{cfg.account_id}-D{day_index}-{seq}"
                    buys.append(
                        TradeProposal(
                            proposal_id=pid,
                            account_id=cfg.account_id,
                            day_index=day_index,
                            ticker=ticker,
                            side=TradeSide.BUY,
                            quantity=qty,
                            estimated_price=px_dec,
                            reason=f"Allocate {ticker} from {cur_w:.2%} toward {tgt_w:.2%}",
                            idempotency_key=f"IDEM-{pid}",
                        )
                    )
        # Execute sells before buys to free liquidity first
        return sells + buys
