"""10x scalability stress test (100k -> 1,000,000 vectorized bond valuations)."""

from __future__ import annotations

import json
import time
import tracemalloc
from pathlib import Path

from benchmarks.baseline import get_env_meta
from data.generator import generate_synthetic_bonds
from src.engine.pricing import price_batch_vectorized_fast


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    # Reuse 50k portfolio across 20 streaming chunks = 1,000,000 bond pricings with bounded memory
    chunk = generate_synthetic_bonds(count=50_000, seed=909)
    _ = price_batch_vectorized_fast(chunk[:100])

    total_priced = 0
    tracemalloc.start()
    t0 = time.perf_counter()
    for _ in range(20):
        res = price_batch_vectorized_fast(chunk)
        total_priced += len(res)
    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report = {
        "workload_name": "stress_1000000_bonds",
        "bonds_priced": total_priced,
        "elapsed_seconds": round(elapsed, 4),
        "throughput_bonds_per_sec": round(total_priced / max(elapsed, 1e-9), 2),
        "peak_memory_mb": round(peak / (1024 * 1024), 2),
        **get_env_meta(),
    }
    (reports_dir / "stress_test_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Stress test result:", report)


if __name__ == "__main__":
    main()
