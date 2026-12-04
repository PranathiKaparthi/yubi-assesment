"""Performance benchmark: 50-account vs 250-account simulation workloads."""

from __future__ import annotations

import csv
import os
import platform
import time
import tracemalloc
from pathlib import Path
from typing import Any

import psutil

from data.generator import generate_client_accounts
from src.config import Settings
from src.services.simulator import run_portfolio_simulation


def get_env_meta() -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_cores_logical": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }


def run_benchmark(num_accounts: int, trading_days: int = 504) -> dict[str, Any]:
    cfg = Settings(num_accounts=num_accounts, trading_days=trading_days, random_seed=42)
    accounts = generate_client_accounts(num_accounts=num_accounts, seed=42)

    use_tm = num_accounts <= 50
    proc = psutil.Process()
    if use_tm:
        tracemalloc.start()
    rss0 = proc.memory_info().rss
    t0 = time.perf_counter()
    sim = run_portfolio_simulation(accounts, settings=cfg, inject_adversarial_proposals=True)
    elapsed = time.perf_counter() - t0
    if use_tm:
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    else:
        peak = max(1, proc.memory_info().rss - rss0)

    acc_days = num_accounts * trading_days
    return {
        "workload_name": f"accounts_{num_accounts}_days_{trading_days}",
        "accounts": num_accounts,
        "trading_days": trading_days,
        "account_days": acc_days,
        "executed_trades": sim.aggregate_metrics["executed_trades"],
        "rejected_unsuitable_proposals": sim.aggregate_metrics["rejected_unsuitable_proposals"],
        "invariant_violations": sim.invariant_summary["invariant_violations"],
        "elapsed_seconds": round(elapsed, 4),
        "throughput_account_days_per_sec": round(acc_days / max(elapsed, 1e-9), 2),
        "peak_memory_mb": round(peak / (1024 * 1024), 2),
        **get_env_meta(),
    }


def main() -> None:
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    rows = [run_benchmark(50, 504), run_benchmark(200, 504)]
    out_csv = reports_dir / "benchmark_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
