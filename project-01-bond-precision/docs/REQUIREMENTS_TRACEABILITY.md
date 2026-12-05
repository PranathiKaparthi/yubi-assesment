# BondPrecision — Requirements Traceability Matrix

| Req ID | Requirement | File | Symbol | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| BP-01 | JSON/CSV ingestion, validation, duplicate check | `src/validators/input_validator.py` | `inspect_bond_dataset` | `tests/adversarial/test_edge_cases.py` | Rejects NaN, bad dates, duplicates | PASS |
| BP-02 | 7 day-count conventions & leap/EOM handling | `src/domain/day_count.py` | `year_fraction` | `tests/unit/test_daycount_and_schedule.py` | Exact ISDA/ICMA/30-360 results | PASS |
| BP-03 | Calendars, business-day rules, short/long stubs | `src/domain/calendars.py`, `src/engine/schedule.py` | `HolidayCalendar`, `generate_cash_flows` | `tests/unit/test_daycount_and_schedule.py` | Adjusted dates & stub flags verified | PASS |
| BP-04 | Clean/Dirty/Accrued/YTM/Greeks/Yield curves | `src/engine/pricing.py`, `src/engine/yield_curve.py` | `price_bond`, `solve_ytm`, `YieldCurve` | `reports/metrics.json` | Max err `4.96e-9`, YTM err `1e-12` | PASS |
| BP-05 | Demand elasticity distinct from duration | `src/engine/pricing.py`, `src/services/scenarios.py` | `compute_demand_elasticity` | `tests/unit/test_pricing_and_reference.py` | Verified inverse price-quantity curve | PASS |
| BP-06 | Independent 50-digit Decimal reference | `src/engine/reference_calculator.py` | `reference_regular_bond_price` | `reports/metrics.json` | 49 bonds cross-checked (`<5e-9`) | PASS |
| BP-07 | 1k / 10k / 100k sequential vs vectorized | `benchmarks/performance.py` | `benchmark_workload` | `reports/benchmark_results.csv` | `18.06x`, `19.54x`, `41.00x` speedups (`50,333/s` at 100k) | PASS |
| BP-08 | Interactive Dashboard (Playwright) & Docker | `src/dashboard/app.py`, `Dockerfile` | Streamlit UI & Container | `validation-evidence/docker/project-01-bond-precision_docker.log`, `ui_validation_report.json` | Live UI PASS (4 tabs, 4 charts, 0 errors); Local Docker + GitHub CI PASS (`appuser`, `run=0`, `pytest=0`, `/health=200`) | PASS |
