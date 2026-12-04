"""100,000-call daily workload and 1,000,000-call 10x bounded-memory streaming stress tests."""

from __future__ import annotations

import csv
import json
import os
import time
import tracemalloc
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from benchmarks.performance import get_environment_metadata
from data.generator import stream_synthetic_calls
from src.config import Settings
from src.domain.models import Decision
from src.main import build_trained_orchestrator
from src.services.orchestrator import AuditOrchestrator

_WORKER_ORCH: AuditOrchestrator | None = None


def _init_worker() -> None:
    global _WORKER_ORCH
    _WORKER_ORCH = build_trained_orchestrator(Settings(worker_count=1), storage=None)


def _process_chunk(chunk: list[dict[str, Any]]) -> tuple[int, int, int, int, int]:
    assert _WORKER_ORCH is not None
    res_list = _WORKER_ORCH.audit_batch_optimized(chunk, persist=False, workers=1, batch_size=len(chunk))
    p = v = r = inv = 0
    for item in res_list:
        if item.decision == Decision.PASS:
            p += 1
        elif item.decision == Decision.VIOLATION:
            v += 1
        elif item.decision == Decision.REVIEW:
            r += 1
        if any(not ic.passed for ic in item.invariant_checks):
            inv += 1
    return len(res_list), p, v, r, inv


def run_streaming_scale(count: int, seed: int, chunk_size: int = 5000, max_workers: int | None = None) -> dict[str, Any]:
    """Stream-process N calls across bounded-memory chunks using multiprocessing workers."""
    workers = max_workers or min(6, os.cpu_count() or 4)
    pass_cnt = viol_cnt = rev_cnt = inv_fail = processed = 0

    tracemalloc.start()
    t0 = time.perf_counter()

    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as pool:
        # Warm-up across workers
        warmup = list(stream_synthetic_calls(200, seed=11, split="warm"))
        _ = list(pool.map(_process_chunk, [warmup]))

        t_stream_start = time.perf_counter()
        pending_futures = []
        chunk: list[dict[str, Any]] = []
        max_inflight = workers * 2

        for raw in stream_synthetic_calls(count=count, seed=seed, split="scale"):
            chunk.append(raw)
            if len(chunk) >= chunk_size:
                pending_futures.append(pool.submit(_process_chunk, chunk))
                chunk = []
                if len(pending_futures) >= max_inflight:
                    done_fut = pending_futures.pop(0)
                    n, p, v, r, inv = done_fut.result()
                    processed += n
                    pass_cnt += p
                    viol_cnt += v
                    rev_cnt += r
                    inv_fail += inv

        if chunk:
            pending_futures.append(pool.submit(_process_chunk, chunk))

        for fut in pending_futures:
            n, p, v, r, inv = fut.result()
            processed += n
            pass_cnt += p
            viol_cnt += v
            rev_cnt += r
            inv_fail += inv

        elapsed = time.perf_counter() - t_stream_start
    _ = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    throughput = round(processed / max(elapsed, 1e-9), 2)
    return {
        "workload_name": f"streaming_{count}",
        "mode": f"bounded_streaming_{workers}w",
        "calls": processed,
        "median_seconds": round(elapsed, 3),
        "throughput_calls_per_sec": throughput,
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "workers": workers,
        "pass_count": pass_cnt,
        "violation_count": viol_cnt,
        "review_count": rev_cnt,
        "invariant_violations": inv_fail,
        "meets_24h_100k_rate": throughput >= (100_000 / 86_400),
        "meets_8h_100k_rate": throughput >= (100_000 / 28_800),
        **get_environment_metadata(),
    }


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    r_100k = run_streaming_scale(count=100_000, seed=1001, chunk_size=5000)
    print("100k scale result:", r_100k)
    r_1m = run_streaming_scale(count=1_000_000, seed=1002, chunk_size=5000)
    print("1M 10x stress result:", r_1m)

    stress_path = reports_dir / "stress_test_results.json"
    stress_path.write_text(json.dumps([r_100k, r_1m], indent=2), encoding="utf-8")

    bench_csv = reports_dir / "benchmark_results.csv"
    extra_rows = [
        {
            "workload_name": r["workload_name"],
            "mode": r["mode"],
            "calls": r["calls"],
            "median_seconds": r["median_seconds"],
            "throughput_calls_per_sec": r["throughput_calls_per_sec"],
            "peak_memory_mb": r["peak_memory_mb"],
            "speedup_vs_baseline": None,
            "os": r["os"],
            "python_version": r["python_version"],
            "cpu_cores_logical": r["cpu_cores_logical"],
            "ram_total_gb": r["ram_total_gb"],
        }
        for r in (r_100k, r_1m)
    ]
    existing_rows: list[dict[str, Any]] = []
    if bench_csv.exists():
        with bench_csv.open("r", encoding="utf-8") as fh:
            existing_rows = [row for row in csv.DictReader(fh) if not row["workload_name"].startswith("streaming_")]
    all_rows = existing_rows + extra_rows
    fieldnames = list(all_rows[0].keys())
    with bench_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)


if __name__ == "__main__":
    main()
