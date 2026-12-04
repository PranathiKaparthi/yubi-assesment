"""CLI entrypoint and sample evaluation runner for BondPrecision."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import save_sample_bonds
from src.config import Settings, get_logger
from src.engine.pricing import price_bond
from src.engine.yield_curve import YieldCurve, YieldCurvePoint
from src.invariants.verifier import verify_batch_invariants
from src.metrics.collector import compute_operational_metrics, compute_reference_accuracy_metrics
from src.validators.input_validator import inspect_bond_dataset, parse_bonds_json


def run_sample_evaluation(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings.from_env()
    logger = get_logger("bondprecision.main")
    base_dir = cfg.base_dir
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    save_sample_bonds(base_dir)
    sample_raw = parse_bonds_json((base_dir / "data" / "sample" / "sample_bonds.json").read_text(encoding="utf-8"))
    eval_raw = parse_bonds_json((base_dir / "data" / "evaluation" / "textbook_bonds.json").read_text(encoding="utf-8"))
    combined_raw = eval_raw + sample_raw

    valid_bonds, dq_report = inspect_bond_dataset(combined_raw)
    (reports_dir / "data_quality_report.json").write_text(json.dumps(dq_report.to_dict(), indent=2), encoding="utf-8")

    proc = psutil.Process()
    proc.cpu_percent(interval=None)
    tracemalloc.start()
    latencies: list[float] = []
    results = []
    t0 = time.perf_counter()
    for b in valid_bonds:
        ts = time.perf_counter()
        results.append(price_bond(b, settings=cfg))
        latencies.append((time.perf_counter() - ts) * 1000.0)
    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    cpu_pct = proc.cpu_percent(interval=None)

    # Also test yield-curve pricing on first sample bond
    sample_curve = YieldCurve(
        [
            YieldCurvePoint(0.5, 0.062),
            YieldCurvePoint(1.0, 0.064),
            YieldCurvePoint(2.0, 0.067),
            YieldCurvePoint(5.0, 0.071),
            YieldCurvePoint(10.0, 0.074),
        ]
    )
    curve_demo = price_bond(valid_bonds[0].model_copy(update={"yield_to_maturity": None}), settings=cfg, yield_curve=sample_curve)

    inv_summary = verify_batch_invariants(results)
    acc_metrics = compute_reference_accuracy_metrics(valid_bonds, results)
    op_metrics = compute_operational_metrics(
        latencies_ms=latencies,
        elapsed_seconds=elapsed,
        total_bonds=len(valid_bonds),
        invariant_violations=int(inv_summary["invariant_violations"]),
        peak_memory_mb=peak_bytes / (1024 * 1024),
        cpu_percent=cpu_pct,
    )

    payload = {
        "run_id": f"bondprecision-sample-{int(time.time())}",
        "data_source_label": "SYNTHETIC_AND_TEXTBOOK_FIXTURES",
        "engine_version": cfg.engine_version,
        "data_quality": dq_report.to_dict(),
        "invariant_summary": inv_summary,
        "reference_accuracy_metrics": acc_metrics,
        "operational_metrics": op_metrics,
        "yield_curve_demo_clean_price": float(curve_demo.clean_price),
        "sample_outputs": [
            {
                "instrument_id": r.instrument_id,
                "clean_price": float(r.clean_price),
                "accrued_interest": float(r.accrued_interest),
                "dirty_price": float(r.dirty_price),
                "ytm": r.yield_to_maturity,
                "modified_duration": r.modified_duration,
                "convexity": r.convexity,
                "dv01": r.dv01,
                "demand_elasticity": r.demand_elasticity,
            }
            for r in results[:20]
        ],
    }
    (reports_dir / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(
        "BondPrecision sample evaluation finished",
        extra={"extra_data": {"bonds": len(results), "elapsed_s": round(elapsed, 3), "inv_violations": inv_summary["invariant_violations"]}},
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="BondPrecision CLI")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "api"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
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
