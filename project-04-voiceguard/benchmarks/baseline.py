"""Baseline vs optimized benchmark runner for VoiceGuard AI."""

from __future__ import annotations

import time
import tracemalloc
from pathlib import Path
from typing import Any

from data.generator import generate_split
from src.config import Settings
from src.main import build_trained_orchestrator
from src.services.storage import AuditStorage


def run_baseline_vs_optimized(count: int = 1000, tmp_dir: Path | None = None) -> dict[str, Any]:
    """Compare sequential unbatched baseline against batched optimized processor on identical inputs."""
    base_dir = tmp_dir or Path("reports")
    base_dir.mkdir(parents=True, exist_ok=True)
    calls, _ = generate_split(count=count, seed=707, split="bench")

    # 1) Baseline sequential (per-call persist + per-call ML inference)
    db_base = base_dir / f"bench_base_{count}.db"
    if db_base.exists():
        db_base.unlink()
    cfg_base = Settings(db_path=db_base, worker_count=1)
    orch_base = build_trained_orchestrator(cfg_base, storage=AuditStorage(db_base))
    # Warmup
    _ = orch_base.audit_batch_baseline(calls[:10], persist=False)

    tracemalloc.start()
    t0 = time.perf_counter()
    res_base = orch_base.audit_batch_baseline(calls, persist=True)
    t_base = time.perf_counter() - t0
    _, peak_base = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # 2) Optimized batched streaming
    db_opt = base_dir / f"bench_opt_{count}.db"
    if db_opt.exists():
        db_opt.unlink()
    cfg_opt = Settings(db_path=db_opt, worker_count=4, batch_size=500)
    orch_opt = build_trained_orchestrator(cfg_opt, storage=AuditStorage(db_opt))
    _ = orch_opt.audit_batch_optimized(calls[:10], persist=False)

    tracemalloc.start()
    t1 = time.perf_counter()
    res_opt = orch_opt.audit_batch_optimized(calls, persist=True)
    t_opt = time.perf_counter() - t1
    _, peak_opt = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Verify identical decisions
    assert len(res_base) == len(res_opt) == count
    mismatches = sum(1 for a, b in zip(res_base, res_opt) if a.decision != b.decision)
    speedup = round(t_base / max(t_opt, 1e-9), 3)
    reduction_pct = round((t_base - t_opt) / max(t_base, 1e-9) * 100.0, 2)

    return {
        "count": count,
        "baseline_seconds": round(t_base, 4),
        "baseline_throughput": round(count / max(t_base, 1e-9), 2),
        "baseline_peak_mb": round(peak_base / (1024 * 1024), 2),
        "optimized_seconds": round(t_opt, 4),
        "optimized_throughput": round(count / max(t_opt, 1e-9), 2),
        "optimized_peak_mb": round(peak_opt / (1024 * 1024), 2),
        "speedup": speedup,
        "runtime_reduction_pct": reduction_pct,
        "decision_mismatches": mismatches,
    }
