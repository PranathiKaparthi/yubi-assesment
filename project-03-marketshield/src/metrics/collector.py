"""Financial, adverse-selection, inventory, and toxic-flow detection metrics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def compute_strategy_metrics(
    mode: str,
    starting_equity: float,
    equity_history: list[float],
    inv_history: list[int],
    realized_pnl: float,
    unrealized_pnl: float,
    gross_spread_capture: float,
    adverse_selection_cost: float,
    total_fees: float,
    mm_fills_count: int,
    orders_submitted: int,
    orders_rejected: int,
    max_abs_inventory: int,
    toxic_alerts_raised: int,
    toxic_true_positives: int,
    toxic_total_ticks: int,
    annualization_ticks: int = 252 * 390,
) -> dict[str, Any]:
    eq = np.asarray(equity_history, dtype=np.float64)
    inv = np.asarray(inv_history, dtype=np.float64)
    net_pnl = float(eq[-1] - starting_equity) if eq.size else 0.0

    rets = np.diff(eq) / np.maximum(eq[:-1], 1e-9) if eq.size >= 2 else np.asarray([], dtype=np.float64)
    std_r = float(np.std(rets, ddof=1)) if rets.size > 1 else 0.0
    mean_r = float(np.mean(rets)) if rets.size > 0 else 0.0
    sharpe = round((mean_r / std_r) * math.sqrt(annualization_ticks), 4) if std_r > 1e-12 else None

    down = np.minimum(0.0, rets)
    down_dev = float(np.sqrt(np.mean(down**2))) if rets.size > 0 else 0.0
    sortino = round((mean_r / down_dev) * math.sqrt(annualization_ticks), 4) if down_dev > 1e-12 else None

    peaks = np.maximum.accumulate(eq) if eq.size else np.asarray([starting_equity])
    dds = (eq - peaks) / np.maximum(peaks, 1e-9) if eq.size else np.asarray([0.0])
    max_dd = float(np.min(dds))

    tox_prec = round(toxic_true_positives / toxic_alerts_raised, 4) if toxic_alerts_raised > 0 else None
    tox_rec = round(toxic_true_positives / toxic_total_ticks, 4) if toxic_total_ticks > 0 else None

    return {
        "strategy_mode": mode,
        "starting_equity": round(starting_equity, 2),
        "ending_equity": round(float(eq[-1]), 2) if eq.size else starting_equity,
        "net_pnl_after_fees": round(net_pnl, 4),
        "realized_pnl": round(realized_pnl, 4),
        "unrealized_pnl": round(unrealized_pnl, 4),
        "gross_spread_capture": round(gross_spread_capture, 4),
        "adverse_selection_cost_5tick": round(adverse_selection_cost, 4),
        "transaction_fees_paid": round(total_fees, 4),
        "sharpe_ratio_tick_ann": sharpe,
        "sortino_ratio_tick_ann": sortino,
        "max_drawdown": round(max_dd, 6),
        "mm_fills_count": mm_fills_count,
        "orders_submitted": orders_submitted,
        "orders_rejected": orders_rejected,
        "fill_rate": round(mm_fills_count / max(orders_submitted, 1), 4),
        "order_rejection_rate": round(orders_rejected / max(orders_submitted, 1), 4),
        "avg_abs_inventory": round(float(np.mean(np.abs(inv))), 2) if inv.size else 0.0,
        "max_abs_inventory_observed": int(np.max(np.abs(inv))) if inv.size else 0,
        "risk_limit_utilization_pct": round((float(np.max(np.abs(inv))) / max(1, max_abs_inventory)) * 100.0, 2) if inv.size else 0.0,
        "toxic_flow_detection_precision": tox_prec,
        "toxic_flow_detection_recall": tox_rec,
    }
