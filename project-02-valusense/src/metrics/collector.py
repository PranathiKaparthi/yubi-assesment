"""Point accuracy, conformal coverage, interval score, calibration error, and OOD metrics."""

from __future__ import annotations

from typing import Any

import numpy as np

from src.domain.models import BondObservation, ValuationPrediction


def winkler_interval_score(y_true: np.ndarray, lower: np.ndarray, upper: np.ndarray, alpha: float) -> float:
    """Proper scoring rule penalizing interval width and misses at significance alpha."""
    width = upper - lower
    under = (2.0 / alpha) * np.maximum(0.0, lower - y_true)
    over = (2.0 / alpha) * np.maximum(0.0, y_true - upper)
    return float(np.mean(width + under + over))


def compute_valuation_metrics(
    observations: list[BondObservation],
    predictions: list[ValuationPrediction],
    use_baseline: bool = False,
) -> dict[str, Any]:
    y_true_list: list[float] = []
    y_pred_list: list[float] = []
    eval_pairs: list[tuple[BondObservation, ValuationPrediction]] = []

    for obs, pred in zip(observations, predictions):
        if obs.observed_price is None:
            continue
        y_true_list.append(float(obs.observed_price))
        y_pred_list.append(pred.baseline_estimate if use_baseline else pred.point_estimate)
        eval_pairs.append((obs, pred))

    if not eval_pairs:
        return {"evaluated_count": 0, "mae": None, "rmse": None, "r2": None}

    y_true = np.asarray(y_true_list, dtype=np.float64)
    y_pred = np.asarray(y_pred_list, dtype=np.float64)
    errs = y_true - y_pred
    abs_errs = np.abs(errs)

    mae = float(np.mean(abs_errs))
    rmse = float(np.sqrt(np.mean(errs**2)))
    med_ae = float(np.median(abs_errs))
    rel_err = float(np.mean(abs_errs / np.maximum(np.abs(y_true), 1e-9)))
    nonzero_mask = np.abs(y_true) > 1e-9
    mape_pct = (
        round(float(np.mean(abs_errs[nonzero_mask] / np.abs(y_true[nonzero_mask])) * 100.0), 4)
        if np.any(nonzero_mask)
        else None
    )

    tss = float(np.sum((y_true - np.mean(y_true)) ** 2))
    rss = float(np.sum(errs**2))
    r2 = round(1.0 - (rss / tss), 6) if tss > 1e-12 else None

    if use_baseline:
        return {
            "evaluated_count": len(eval_pairs),
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "mape_pct": mape_pct,
            "median_ae": round(med_ae, 4),
            "mean_relative_error": round(rel_err, 6),
            "r2": r2,
        }

    # Conformal coverage, mean width, calibration error, Winkler interval score
    interval_stats: dict[str, dict[str, float]] = {}
    cal_errors: list[float] = []
    for label, nom in (("80%", 0.80), ("90%", 0.90), ("95%", 0.95)):
        los = np.asarray([p.intervals[label].lower for _, p in eval_pairs], dtype=np.float64)
        his = np.asarray([p.intervals[label].upper for _, p in eval_pairs], dtype=np.float64)
        covered = (y_true >= los) & (y_true <= his)
        emp_cov = float(np.mean(covered))
        mean_w = float(np.mean(his - los))
        cal_err = abs(emp_cov - nom)
        cal_errors.append(cal_err)
        winkler = winkler_interval_score(y_true, los, his, alpha=1.0 - nom)
        interval_stats[label] = {
            "nominal_coverage": nom,
            "empirical_coverage": round(emp_cov, 4),
            "calibration_error": round(cal_err, 4),
            "mean_interval_width": round(mean_w, 4),
            "interval_score": round(winkler, 4),
        }

    # Subgroup metrics: low-liquidity vs normal, and shock vs non-shock
    low_liq_idx = [i for i, (o, _) in enumerate(eval_pairs) if o.trade_count_30d < 3 or o.days_since_last_trade > 30]
    shock_idx = [i for i, (o, _) in enumerate(eval_pairs) if o.is_shock_regime]

    def _sub_mae(idxs: list[int]) -> float | None:
        return round(float(np.mean(abs_errs[idxs])), 4) if idxs else None

    # OOD detection accuracy against labeled shock/unseen cases
    ood_tp = sum(1 for o, p in eval_pairs if o.is_shock_regime and p.human_review_recommended)
    ood_fn = sum(1 for o, p in eval_pairs if o.is_shock_regime and not p.human_review_recommended)
    ood_fp = sum(1 for o, p in eval_pairs if not o.is_shock_regime and p.is_ood)
    ood_rec = round(ood_tp / (ood_tp + ood_fn), 4) if (ood_tp + ood_fn) > 0 else None

    return {
        "evaluated_count": len(eval_pairs),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mape_pct": mape_pct,
        "median_ae": round(med_ae, 4),
        "mean_relative_error": round(rel_err, 6),
        "r2": r2,
        "intervals": interval_stats,
        "mean_calibration_error": round(float(np.mean(cal_errors)), 4),
        "low_liquidity_mae": _sub_mae(low_liq_idx),
        "market_shock_mae": _sub_mae(shock_idx),
        "human_review_rate_pct": round(
            sum(1 for _, p in eval_pairs if p.human_review_recommended) / len(eval_pairs) * 100.0, 2
        ),
        "ood_shock_recall": ood_rec,
        "ood_false_flags_in_normal": ood_fp,
    }
