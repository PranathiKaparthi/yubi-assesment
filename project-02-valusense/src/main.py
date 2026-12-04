"""CLI entrypoint for ValuSense AI."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import generate_chronological_splits, save_sample_data
from src.config import Settings, get_logger
from src.engine.valuation import ValuSenseEngine
from src.invariants.verifier import verify_valuation_invariants
from src.metrics.collector import compute_valuation_metrics
from src.validators.input_validator import inspect_valuation_dataset, verify_chronological_no_leakage


def run_sample_evaluation(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings.from_env()
    logger = get_logger("valusense.main")
    base_dir = cfg.base_dir
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    save_sample_data(base_dir)
    train, cal, test = generate_chronological_splits(n_train=900, n_cal=350, n_test=350, seed=cfg.random_seed)
    verify_chronological_no_leakage(train, cal, test)

    _, dq = inspect_valuation_dataset([x.model_dump() for x in (train + cal + test)], cfg.stale_days_threshold)
    (reports_dir / "data_quality_report.json").write_text(json.dumps(dq.to_dict(), indent=2), encoding="utf-8")

    engine = ValuSenseEngine(cfg)
    t_fit0 = time.perf_counter()
    engine.fit_and_calibrate(train, cal)
    fit_seconds = time.perf_counter() - t_fit0

    proc = psutil.Process()
    proc.cpu_percent(interval=None)
    tracemalloc.start()
    t0 = time.perf_counter()
    preds = engine.predict(test)
    infer_seconds = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    cpu_pct = proc.cpu_percent(interval=None)

    inv_summary = verify_valuation_invariants(preds)
    ml_metrics = compute_valuation_metrics(test, preds, use_baseline=False)
    base_metrics = compute_valuation_metrics(test, preds, use_baseline=True)

    # Also compute in-distribution (non-shock) vs shock split coverage honestly
    normal_pairs = [(o, p) for o, p in zip(test, preds) if not o.is_shock_regime and not p.is_ood]
    normal_metrics = compute_valuation_metrics([o for o, _ in normal_pairs], [p for _, p in normal_pairs], use_baseline=False)

    payload = {
        "run_id": f"valusense-sample-{int(time.time())}",
        "data_source_label": "SYNTHETIC_ILLIQUID_BONDS",
        "model_version": cfg.model_version,
        "data_version": cfg.data_version,
        "data_quality": dq.to_dict(),
        "invariant_summary": inv_summary,
        "baseline_metrics": base_metrics,
        "ml_conformal_metrics_all_test": ml_metrics,
        "ml_conformal_metrics_exchangeable_in_dist": normal_metrics,
        "operational_metrics": {
            "fit_seconds": round(fit_seconds, 4),
            "inference_seconds": round(infer_seconds, 4),
            "throughput_bonds_per_sec": round(len(test) / max(infer_seconds, 1e-9), 2),
            "avg_latency_ms": round(infer_seconds / max(len(test), 1) * 1000.0, 4),
            "peak_memory_mb": round(peak / (1024 * 1024), 2),
            "cpu_utilization_pct": round(cpu_pct, 2),
        },
        "sample_predictions": [
            {
                "instrument_id": p.instrument_id,
                "observed_price": o.observed_price,
                "point_estimate": p.point_estimate,
                "baseline_estimate": p.baseline_estimate,
                "pi_95_lower": p.intervals["95%"].lower,
                "pi_95_upper": p.intervals["95%"].upper,
                "is_ood": p.is_ood,
                "stale_quote": p.stale_quote,
                "human_review_recommended": p.human_review_recommended,
            }
            for o, p in list(zip(test, preds))[:30]
        ],
    }
    (reports_dir / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(
        "ValuSense evaluation finished",
        extra={"extra_data": {"test_count": len(test), "ml_mae": ml_metrics["mae"], "base_mae": base_metrics["mae"], "inv_violations": inv_summary["invariant_violations"]}},
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ValuSense AI CLI")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "api"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args(argv)

    cfg = Settings.from_env()
    if args.command == "run":
        payload = run_sample_evaluation(cfg)
        if payload["invariant_summary"]["invariant_violations"] > 0:
            return 1
        return 0
    if args.command == "api":
        import uvicorn

        uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
