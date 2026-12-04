"""Training and batch inference benchmarks (normal & 10x scale)."""

from __future__ import annotations

import csv
import json
import os
import platform
import time
import tracemalloc
from pathlib import Path
from typing import Any

import psutil

from data.generator import generate_chronological_splits
from src.config import Settings
from src.engine.valuation import ValuSenseEngine


def run_benchmark(n_test: int) -> dict[str, Any]:
    train, cal, test = generate_chronological_splits(n_train=1000, n_cal=400, n_test=n_test, seed=42)
    eng = ValuSenseEngine(Settings())
    t_fit0 = time.perf_counter()
    eng.fit_and_calibrate(train, cal)
    fit_s = time.perf_counter() - t_fit0

    _ = eng.predict(test[:20])
    tracemalloc.start()
    t0 = time.perf_counter()
    preds = eng.predict(test)
    inf_s = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "workload_name": f"infer_{len(preds)}_bonds",
        "test_bonds": len(preds),
        "fit_seconds": round(fit_s, 4),
        "inference_seconds": round(inf_s, 4),
        "throughput_bonds_per_sec": round(len(preds) / max(inf_s, 1e-9), 2),
        "peak_memory_mb": round(peak / (1024 * 1024), 2),
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_cores_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }


def main() -> None:
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    rows = [run_benchmark(350), run_benchmark(3500)]
    with (reports_dir / "benchmark_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (reports_dir / "stress_test_results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
