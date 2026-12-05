# BondPrecision — Final & Mathematical Validation Report

- **Status:** **PASS** (Local Engine, Reference Accuracy, Invariants, 16 Tests, Live Streamlit UI, 100k/1M Benchmarks, Security Audit, Clean-Env Repro, Local Docker & GitHub Actions CI)
- **Container Runtime Verification (`validation-evidence/docker/project-01-bond-precision_docker.log`):** Local Docker `PASS` (`bond-precision:local`, `1301.13 MB`, `appuser`, `src.main run=0` in `5.61s`, `pytest=0` in `10.70s`, API `/health -> 200`); GitHub Actions `ubuntu-latest` CI [`#47530131976`](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47530131976) `PASS`.
- **Tests & Quality Gates (`validation-evidence/tests/project-01-bond-precision_junit.xml`):** `16 passed, 0 failed, 0 skipped` (`10.49s` JUnit / `pytest`), `0` Ruff errors, `0` Mypy errors (`24` source files), **`86.64%`** total coverage / **`95.51%`** backend coverage omitting UI (`pricing.py` `96.9%`, `schedule.py` `100.0%`, `yield_curve.py` `96.6%`, `reference_calculator.py` `98.5%`, `api/app.py` `94.9%`, `input_validator.py` `95.2%`), **`0` CVEs** (`pip-audit`).
- **Reference Cross-Validation (`49` regular/zero bonds vs 50-digit Decimal reference, `reports/metrics.json`):**
  - `mean_absolute_pricing_error`: **`2.553e-09`** | `max_absolute_pricing_error`: **`4.956e-09`**
  - `mean_relative_pricing_error`: **`1.9e-11`** | `max_yield_estimation_error`: **`1e-12`**
  - `max_accrued_interest_error`: **`0.0`** | `max_cash_flow_reconciliation_error`: **`0.0`**
  - `max_modified_duration_error`: **`4.744e-09`** | `max_convexity_error`: **`4.86e-09`**
- **Sample Run & Invariants (`reports/metrics.json`):** `204` valid bonds priced in `0.8734s` (`233.57 bonds/s`, `6.39 MB` RAM); **`0` violations** across `1,020` invariant checks (`5` per bond).
- **Benchmarks (`reports/benchmark_results.csv`):**
  - `1,000` bonds: `4.681s` -> `0.2592s` (**`18.06x`** speedup, `3,858.03 bonds/s`)
  - `10,000` bonds: `46.8059s` -> `2.3954s` (**`19.54x`** speedup, `4,174.74 bonds/s`)
  - `100,000` bonds: `81.4517s` (`1,227.72/s`) -> **`1.9868s` (`50,332.88 bonds/s`, `41.00x` speedup, `78.41 MB` RAM)**
  - `1,000,000` stress (`reports/stress_test_results.json`): **`232.5746s`** (`4,299.70 bonds/s` with `tracemalloc` active; **`55.29 MB`** peak RAM).
- **Playwright Live UI Verification (`validation-evidence/ui_validation_report.json`):** **PASS** on port `8511` (`4` tabs clicked, `4` Plotly charts rendered, `6` KPI metrics matched `metrics.json`, `0` console/page errors, screenshot `validation-evidence/screenshots/p1_bondprecision_dashboard.png`).
