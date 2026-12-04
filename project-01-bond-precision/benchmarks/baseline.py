"""Sequential vs vectorized batch pricing comparison on identical bond portfolios."""

from __future__ import annotations

import os
import platform
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import generate_synthetic_bonds
from src.engine.pricing import price_batch_sequential, price_batch_vectorized_fast


def get_env_meta() -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_cores_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }


def benchmark_workload(count: int, seed: int = 42) -> list[dict[str, Any]]:
    bonds = generate_synthetic_bonds(count=count, seed=seed)
    meta = get_env_meta()

    # Warmup
    _ = price_batch_sequential(bonds[:20])
    _ = price_batch_vectorized_fast(bonds[:20])

    use_tracemalloc = count <= 10_000
    proc = psutil.Process()
    if use_tracemalloc:
        tracemalloc.start()
    rss_before = proc.memory_info().rss
    t0 = time.perf_counter()
    seq_res = price_batch_sequential(bonds)
    seq_s = time.perf_counter() - t0
    if use_tracemalloc:
        _, seq_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    else:
        seq_peak = max(1, proc.memory_info().rss - rss_before)

    if use_tracemalloc:
        tracemalloc.start()
    rss_before2 = proc.memory_info().rss
    t1 = time.perf_counter()
    vec_res = price_batch_vectorized_fast(bonds)
    vec_s = time.perf_counter() - t1
    if use_tracemalloc:
        _, vec_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    else:
        vec_peak = max(1, proc.memory_info().rss - rss_before2)

    assert len(seq_res) == len(vec_res) == count
    speedup = round(seq_s / max(vec_s, 1e-9), 2)

    return [
        {
            "workload_name": f"bonds_{count}",
            "mode": "sequential_scalar",
            "bonds": count,
            "seconds": round(seq_s, 4),
            "throughput_bonds_per_sec": round(count / max(seq_s, 1e-9), 2),
            "peak_memory_mb": round(seq_peak / (1024 * 1024), 2),
            "speedup_vs_baseline": 1.0,
            **meta,
        },
        {
            "workload_name": f"bonds_{count}",
            "mode": "optimized_vectorized",
            "bonds": count,
            "seconds": round(vec_s, 4),
            "throughput_bonds_per_sec": round(count / max(vec_s, 1e-9), 2),
            "peak_memory_mb": round(vec_peak / (1024 * 1024), 2),
            "speedup_vs_baseline": speedup,
            **meta,
        },
    ]
