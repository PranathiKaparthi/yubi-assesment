"""Run 1,000, 10,000, and 100,000 bond benchmarks comparing sequential vs vectorized batch pricing."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from benchmarks.baseline import benchmark_workload


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for n in (1_000, 10_000, 100_000):
        pair = benchmark_workload(count=n, seed=42 + n)
        rows.extend(pair)
        for r in pair:
            print(r)

    out_csv = reports_dir / "benchmark_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {out_csv}")


if __name__ == "__main__":
    main()
