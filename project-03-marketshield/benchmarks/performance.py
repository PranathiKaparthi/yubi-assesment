"""Event-processing throughput benchmark (2k normal vs 20k 10x adversarial ticks)."""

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

from src.config import Settings
from src.domain.models import StrategyMode
from src.engine.adversarial_sim import generate_adversarial_event_stream, run_market_making_simulation


def run_benchmark(ticks: int) -> dict[str, Any]:
    cfg = Settings(sim_ticks=ticks, random_seed=42)
    events = generate_adversarial_event_stream(ticks=ticks, seed=42)
    _ = run_market_making_simulation(events[:100], StrategyMode.AVELLANEDA_STOIKOV, settings=cfg)

    tracemalloc.start()
    t0 = time.perf_counter()
    res = run_market_making_simulation(events, StrategyMode.AVELLANEDA_STOIKOV, settings=cfg)
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "workload_name": f"sim_{ticks}_ticks",
        "ticks": ticks,
        "fills": res.metrics["mm_fills_count"],
        "invariant_violations": res.invariant_summary["invariant_violations"],
        "elapsed_seconds": round(elapsed, 4),
        "throughput_ticks_per_sec": round(ticks / max(elapsed, 1e-9), 2),
        "peak_memory_mb": round(peak / (1024 * 1024), 2),
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_cores_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }


def main() -> None:
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    rows = [run_benchmark(2_000), run_benchmark(20_000)]
    with (reports_dir / "benchmark_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (reports_dir / "stress_test_results.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
