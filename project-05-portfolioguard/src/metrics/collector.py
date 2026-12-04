"""Portfolio performance, risk (Sharpe, Sortino, VaR, CVaR), and compliance metrics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from src.services.ledger import AccountLedger


def compute_account_metrics(
    ledger: AccountLedger,
    annualization: int = 252,
    risk_free_rate: float = 0.04,
    var_conf: float = 0.95,
) -> dict[str, Any]:
    navs = np.asarray(ledger.daily_nav_history, dtype=np.float64)
    if navs.size < 2 or navs[0] <= 0.0:
        return {
            "account_id": ledger.account_id,
            "risk_profile": ledger.config.risk_profile.value,
            "starting_nav": float(ledger.config.initial_cash),
            "ending_nav": float(navs[-1]) if navs.size else float(ledger.config.initial_cash),
            "cumulative_return": None,
            "cagr": None,
            "annualized_volatility": None,
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "max_drawdown": None,
            "var_95_daily": None,
            "cvar_95_daily": None,
        }

    rets = np.diff(navs) / navs[:-1]
    cum_ret = (navs[-1] / navs[0]) - 1.0
    years = max(1e-6, (navs.size - 1) / float(annualization))
    cagr = (navs[-1] / navs[0]) ** (1.0 / years) - 1.0 if navs[-1] > 0 else None

    vol_ann = float(np.std(rets, ddof=1) * math.sqrt(annualization)) if rets.size > 1 else 0.0
    mean_ann = float(np.mean(rets) * annualization)
    sharpe = (mean_ann - risk_free_rate) / vol_ann if vol_ann > 1e-12 else None

    rf_daily = risk_free_rate / float(annualization)
    downside = np.minimum(0.0, rets - rf_daily)
    down_dev = float(np.sqrt(np.mean(downside**2)) * math.sqrt(annualization))
    sortino = (mean_ann - risk_free_rate) / down_dev if down_dev > 1e-12 else None

    peaks = np.maximum.accumulate(navs)
    drawdowns = (navs - peaks) / peaks
    max_dd = float(np.min(drawdowns))

    alpha = 1.0 - var_conf
    var_val = float(np.percentile(rets, alpha * 100.0))
    tail = rets[rets <= var_val]
    cvar_val = float(np.mean(tail)) if tail.size > 0 else var_val

    avg_nav = float(np.mean(navs))
    turnover = float(ledger.total_traded_notional) / max(avg_nav, 1e-9)

    approved = sum(1 for d in ledger.decisions if d.approved)
    rejected = sum(1 for d in ledger.decisions if not d.approved)
    rejected_unsuitable = sum(1 for d in ledger.decisions if not d.approved and d.is_unsuitable_attempt)

    return {
        "account_id": ledger.account_id,
        "risk_profile": ledger.config.risk_profile.value,
        "starting_nav": round(float(navs[0]), 2),
        "ending_nav": round(float(navs[-1]), 2),
        "cash_balance": round(float(ledger.cash), 2),
        "cumulative_return": round(cum_ret, 6),
        "cagr": round(cagr, 6) if cagr is not None else None,
        "annualized_volatility": round(vol_ann, 6),
        "sharpe_ratio": round(sharpe, 4) if sharpe is not None else None,
        "sortino_ratio": round(sortino, 4) if sortino is not None else None,
        "max_drawdown": round(max_dd, 6),
        "var_95_daily": round(var_val, 6),
        "cvar_95_daily": round(cvar_val, 6),
        "portfolio_turnover": round(turnover, 4),
        "total_fees_paid": round(float(ledger.total_fees_paid), 2),
        "total_proposals": len(ledger.decisions),
        "approved_proposals": approved,
        "rejected_proposals": rejected,
        "rejected_unsuitable_proposals": rejected_unsuitable,
        "executed_trades": len(ledger.executed_trades),
        "passive_drift_events": len(ledger.passive_drift_events),
    }
