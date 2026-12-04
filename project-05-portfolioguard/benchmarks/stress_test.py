"""10x Scalability Stress Test: 500 independent client accounts over 504 trading days."""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.performance import run_benchmark


def main() -> None:
    reports_dir = Path(__file__).resolve().parent.parent / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    res = run_benchmark(num_accounts=500, trading_days=504)
    (reports_dir / "stress_test_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("500-account 10x stress test:", res)


if __name__ == "__main__":
    main()
