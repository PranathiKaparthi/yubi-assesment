"""CLI entrypoint for PortfolioGuard AI."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import generate_client_accounts, save_sample_accounts
from src.config import Settings, get_logger
from src.services.simulator import run_portfolio_simulation
from src.validators.input_validator import validate_accounts_and_market


def run_sample_evaluation(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings.from_env()
    logger = get_logger("portfolioguard.main")
    base_dir = cfg.base_dir
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    save_sample_accounts(base_dir, num_accounts=cfg.num_accounts, seed=cfg.random_seed)
    accounts = generate_client_accounts(num_accounts=cfg.num_accounts, seed=cfg.random_seed)

    proc = psutil.Process()
    proc.cpu_percent(interval=None)
    tracemalloc.start()
    t0 = time.perf_counter()

    sim = run_portfolio_simulation(accounts, settings=cfg, inject_adversarial_proposals=True)

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    cpu_pct = proc.cpu_percent(interval=None)

    dq = validate_accounts_and_market(accounts, sim.market_history)
    (reports_dir / "data_quality_report.json").write_text(json.dumps(dq.to_dict(), indent=2), encoding="utf-8")

    payload = {
        "run_id": f"portfolioguard-sample-{int(time.time())}",
        "data_source_label": "SYNTHETIC_2YEAR_50_ACCOUNTS",
        "engine_version": cfg.engine_version,
        "data_quality": dq.to_dict(),
        "invariant_summary": sim.invariant_summary,
        "aggregate_metrics": sim.aggregate_metrics,
        "operational_metrics": {
            "elapsed_seconds": round(elapsed, 4),
            "account_days_processed": len(accounts) * cfg.trading_days,
            "throughput_account_days_per_sec": round((len(accounts) * cfg.trading_days) / max(elapsed, 1e-9), 2),
            "peak_memory_mb": round(peak / (1024 * 1024), 2),
            "cpu_utilization_pct": round(cpu_pct, 2),
        },
        "account_metrics": sim.account_metrics,
        "benchmark_nav_history": sim.benchmark_nav_history,
    }
    (reports_dir / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(
        "PortfolioGuard simulation finished",
        extra={
            "extra_data": {
                "accounts": len(accounts),
                "days": cfg.trading_days,
                "elapsed_s": round(elapsed, 3),
                "invariant_violations": sim.invariant_summary["invariant_violations"],
                "rejected_unsuitable": sim.aggregate_metrics["rejected_unsuitable_proposals"],
            }
        },
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PortfolioGuard AI CLI")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "api"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8005)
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
