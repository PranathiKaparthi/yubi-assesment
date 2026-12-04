"""CLI entrypoint for MarketShield strategy comparison and invariant verification."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import save_sample_events
from src.config import Settings, get_logger
from src.domain.models import StrategyMode
from src.engine.adversarial_sim import (
    generate_adversarial_event_stream,
    run_market_making_simulation,
)
from src.invariants.verifier import verify_all_strategy_invariants
from src.validators.input_validator import MarketDataQualityReport


def run_sample_evaluation(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings.from_env()
    logger = get_logger("marketshield.main")
    base_dir = cfg.base_dir
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    save_sample_events(base_dir, ticks=500, seed=cfg.random_seed)
    events = generate_adversarial_event_stream(ticks=cfg.sim_ticks, seed=cfg.random_seed)

    dq = MarketDataQualityReport(
        total_ticks=len(events),
        valid_ticks=len(events),
        invalid_ticks=0,
        toxic_events=sum(sum(1 for _, _, _, tox in e.taker_arrivals if tox) for e in events),
        liquidity_withdrawal_ticks=sum(1 for e in events if e.liquidity_withdrawn),
        shock_gap_ticks=sum(1 for e in events if e.regime == "MARKET_GAP_SHOCK"),
    )
    (reports_dir / "data_quality_report.json").write_text(json.dumps(dq.to_dict(), indent=2), encoding="utf-8")

    proc = psutil.Process()
    proc.cpu_percent(interval=None)
    tracemalloc.start()
    t0 = time.perf_counter()

    runs = [run_market_making_simulation(events, mode, settings=cfg) for mode in StrategyMode]

    elapsed = time.perf_counter() - t0
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    cpu_pct = proc.cpu_percent(interval=None)

    inv_summary = verify_all_strategy_invariants(runs)

    # Multi-seed return distribution across 5 out-of-sample seeds for Avellaneda-Stoikov
    seed_returns: list[dict[str, Any]] = []
    for s in (101, 202, 303, 404, 505):
        ev_s = generate_adversarial_event_stream(ticks=1000, seed=s)
        r_s = run_market_making_simulation(ev_s, StrategyMode.AVELLANEDA_STOIKOV, settings=cfg)
        seed_returns.append(
            {
                "seed": s,
                "net_pnl_after_fees": r_s.metrics["net_pnl_after_fees"],
                "max_drawdown": r_s.metrics["max_drawdown"],
                "max_abs_inventory": r_s.metrics["max_abs_inventory_observed"],
                "invariant_violations": r_s.invariant_summary["invariant_violations"],
            }
        )

    payload = {
        "run_id": f"marketshield-sample-{int(time.time())}",
        "data_source_label": "SYNTHETIC_ADVERSARIAL_LOB_SIMULATION",
        "tournament_integration_status": "AWAITING_OFFICIAL_SPEC",
        "engine_version": cfg.engine_version,
        "data_quality": dq.to_dict(),
        "invariant_summary": inv_summary,
        "strategy_comparison": {r.mode.value: r.metrics for r in runs},
        "multi_seed_oos_distribution": seed_returns,
        "operational_metrics": {
            "elapsed_seconds": round(elapsed, 4),
            "events_processed": len(events) * len(runs),
            "throughput_events_per_sec": round((len(events) * len(runs)) / max(elapsed, 1e-9), 2),
            "peak_memory_mb": round(peak / (1024 * 1024), 2),
            "cpu_utilization_pct": round(cpu_pct, 2),
        },
        "sample_timeline_as": runs[-1].timeline[-100:],
        "sample_fills_as": [f.model_dump(mode="json") for f in runs[-1].fills[-50:]],
        "final_book_depth_as": runs[-1].final_book_depth,
    }
    (reports_dir / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(
        "MarketShield simulation finished",
        extra={"extra_data": {"ticks": cfg.sim_ticks, "elapsed_s": round(elapsed, 3), "inv_violations": inv_summary["total_invariant_violations"]}},
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MarketShield CLI")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "api"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8003)
    args = parser.parse_args(argv)

    cfg = Settings.from_env()
    if args.command == "run":
        payload = run_sample_evaluation(cfg)
        if payload["invariant_summary"]["total_invariant_violations"] > 0:
            return 1
        return 0
    if args.command == "api":
        import uvicorn

        uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
