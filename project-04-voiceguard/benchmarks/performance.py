"""Multi-workload performance benchmark suite with hardware metadata and CSV reporting."""

from __future__ import annotations

import csv
import os
import platform
import statistics
import time
import tracemalloc
from pathlib import Path
from typing import Any

import psutil

from benchmarks.baseline import run_baseline_vs_optimized
from data.generator import generate_split
from src.config import Settings
from src.main import build_trained_orchestrator


def get_environment_metadata() -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_cores_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }


def run_performance_suite() -> list[dict[str, Any]]:
    base_dir = Path(__file__).resolve().parent.parent
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    env_meta = get_environment_metadata()

    rows: list[dict[str, Any]] = []

    # 1. Baseline vs Optimized with SQLite persistence (500 and 1500 calls)
    for n in (500, 1500):
        comp = run_baseline_vs_optimized(count=n, tmp_dir=reports_dir)
        rows.append(
            {
                "workload_name": f"persisted_{n}",
                "mode": "baseline_sequential",
                "calls": n,
                "median_seconds": comp["baseline_seconds"],
                "throughput_calls_per_sec": comp["baseline_throughput"],
                "peak_memory_mb": comp["baseline_peak_mb"],
                "speedup_vs_baseline": 1.0,
                **env_meta,
            }
        )
        rows.append(
            {
                "workload_name": f"persisted_{n}",
                "mode": "optimized_batched",
                "calls": n,
                "median_seconds": comp["optimized_seconds"],
                "throughput_calls_per_sec": comp["optimized_throughput"],
                "peak_memory_mb": comp["optimized_peak_mb"],
                "speedup_vs_baseline": comp["speedup"],
                **env_meta,
            }
        )

    # 2. Multi-run median measurement for 5,000-call burst (in-memory audit engine)
    calls_5k, _ = generate_split(count=5000, seed=808, split="burst5k")
    orch = build_trained_orchestrator(Settings(worker_count=4, batch_size=1000), storage=None)
    _ = orch.audit_batch_optimized(calls_5k[:50], persist=False)

    durations: list[float] = []
    peaks: list[float] = []
    for _ in range(3):
        tracemalloc.start()
        t0 = time.perf_counter()
        _ = orch.audit_batch_optimized(calls_5k, persist=False, workers=4, batch_size=1000)
        durations.append(time.perf_counter() - t0)
        _, pk = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peaks.append(pk / (1024 * 1024))

    med_s = statistics.median(durations)
    rows.append(
        {
            "workload_name": "burst_5000_inmemory",
            "mode": "optimized_batched",
            "calls": 5000,
            "median_seconds": round(med_s, 4),
            "throughput_calls_per_sec": round(5000 / max(med_s, 1e-9), 2),
            "peak_memory_mb": round(statistics.median(peaks), 2),
            "speedup_vs_baseline": None,
            **env_meta,
        }
    )

    out_csv = reports_dir / "benchmark_results.csv"
    fieldnames = list(rows[0].keys())
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote benchmark results to {out_csv}")
    for r in rows:
        print(r)
    return rows


if __name__ == "__main__":
    run_performance_suite()
