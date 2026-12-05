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

    # Invested-holdings concentration (normalized Herfindahl-Hirschman Index in [1/N, 1.0])
    ending_nav = float(navs[-1]) if navs.size else 0.0
    pos_values: list[float] = []
    for t, q in ledger.holdings.items():
        if q <= 0:
            continue
        px = ledger.last_known_prices.get(t)
        if px is not None and px > 0:
            pos_values.append(float(q) * px)
    invested_total = sum(pos_values)
    invested_weights = [v / invested_total for v in pos_values] if invested_total > 1e-12 else []
    hhi = float(sum(w * w for w in invested_weights)) if invested_weights else 0.0
    eff_n = (1.0 / hhi) if hhi > 1e-12 else 0.0
    max_pos_w = (max(pos_values) / ending_nav) if (pos_values and ending_nav > 1e-12) else 0.0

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
        "herfindahl_concentration": round(hhi, 6),
        "effective_n_assets": round(eff_n, 4),
        "max_asset_weight_observed": round(max_pos_w, 6),
        "portfolio_turnover": round(turnover, 4),
        "total_fees_paid": round(float(ledger.total_fees_paid), 2),
        "total_proposals": len(ledger.decisions),
        "approved_proposals": approved,
        "rejected_proposals": rejected,
        "rejected_unsuitable_proposals": rejected_unsuitable,
        "executed_trades": len(ledger.executed_trades),
        "passive_drift_events": len(ledger.passive_drift_events),
    }


def compute_asset_return_correlations(
    price_series_by_ticker: dict[str, list[float | None]],
) -> dict[str, dict[str, float]]:
    """Compute pairwise Pearson correlation matrix of daily returns across universe assets."""
    tickers = sorted(price_series_by_ticker.keys())
    rets_map: dict[str, list[float]] = {}
    for t in tickers:
        series = price_series_by_ticker[t]
        r_list: list[float] = []
        for i in range(1, len(series)):
            p0, p1 = series[i - 1], series[i]
            if p0 is not None and p1 is not None and p0 > 0.0 and p1 > 0.0:
                r_list.append((p1 / p0) - 1.0)
            else:
                r_list.append(0.0)
        rets_map[t] = r_list

    corr_matrix: dict[str, dict[str, float]] = {}
    for t1 in tickers:
        row: dict[str, float] = {}
        x = np.asarray(rets_map[t1], dtype=np.float64)
        for t2 in tickers:
            y = np.asarray(rets_map[t2], dtype=np.float64)
            if x.size < 2 or y.size < 2 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
                row[t2] = 1.0 if t1 == t2 else 0.0
            else:
                val = float(np.corrcoef(x, y)[0, 1])
                row[t2] = round(val if math.isfinite(val) else (1.0 if t1 == t2 else 0.0), 4)
        corr_matrix[t1] = row
    return corr_matrix
