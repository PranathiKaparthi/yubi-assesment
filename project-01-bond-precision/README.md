# BondPrecision — High-Precision Bond Pricing Engine

## Business Problem & Overview

Fixed-income valuation requires exact adherence to day-count conventions, business-day calendars, stub coupon periods, and numerical root-finding tolerances. **BondPrecision** is a deterministic, high-throughput pricing engine implementing 7 day-count conventions, 4 business-day adjustments, short/long front/back stub schedules, yield-curve interpolation (`LINEAR`, `LOG_LINEAR_DF`, `NATURAL_CUBIC_SPLINE`), safeguarded Newton-Raphson + Brent (`disp=False`) YTM root-finding (`xtol=1e-12`), Greeks (`Macaulay`, `Modified`, `Convexity`, `DV01`), and a vectorized NumPy batch engine achieving **`41.00x` speedup** on `100,000` bonds.

## Architecture

```mermaid
flowchart LR
    A[JSON / CSV Term Sheets] --> B[Schema & Date Validator]
    B --> C[Holiday Calendar & Stub Schedule Generator]
    C --> D[Day-Count Engine: 7 Variants]
    D --> E[Flat YTM / Yield Curve / Vectorized Pricer]
    D --> F[50-Digit Decimal Independent Reference]
    E --> G[Invariant Verifier: Dirty=Clean+AI, Monotonicity, Round-Trip]
    E & F --> H[Metrics, FastAPI & Streamlit/Plotly Console]
```

## Setup & Execution

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.lock
.venv/Scripts/python.exe -m src.main run
.venv/Scripts/python.exe -m coverage run --source=src -m pytest --junitxml=reports/test_results.xml
.venv/Scripts/python.exe -m benchmarks.performance
.venv/Scripts/python.exe -m streamlit run src/dashboard/app.py
```

## Measured Accuracy & Performance (`reports/metrics.json`, `reports/benchmark_results.csv`)

- **Independent 50-Digit Reference Cross-Check (`49` regular/zero-coupon bonds):**
  - Mean Absolute Pricing Error: **`2.553e-09`** | Max Absolute Error: **`4.956e-09`**
  - Mean Relative Pricing Error: **`1.9e-11`** | Max YTM Estimation Error: **`1e-12`**
  - Max Accrued Interest Error: **`0.0`** | Max Cash-Flow Reconciliation Error: **`0.0`**
  - Invariant Violations: **`0`** across `1,020` checks (`204` bonds in `0.918s`).
- **Sequential vs. Vectorized Batch Speedup (`reports/benchmark_results.csv`):**
  - `1,000` bonds: `4.6810s` -> `0.2592s` (**`18.06x`**, `3,858.03 bonds/sec`)
  - `10,000` bonds: `46.8059s` -> `2.3954s` (**`19.54x`**, `4,174.74 bonds/sec`)
  - `100,000` bonds: `81.4517s` -> **`1.9868s` (`50,332.88 bonds/sec`, `41.00x` speedup)**
- **1M-Bond 10x Stress Benchmark (`reports/stress_test_results.json`):** `1,000,000` bonds priced in **`232.5746s`** (`4,299.70 bonds/sec` with `tracemalloc` active; `55.29 MB` peak RAM).
- **Tests & Quality:** `16/16` passed (`pytest`), `0` Ruff errors, `0` Mypy errors (`24` files), **`96%`** backend coverage (`pricing.py` `97%`, `schedule.py` `100%`, `yield_curve.py` `97%`), `0` Bandit findings, `0` pip-audit CVEs.
- **Dashboard UI (Playwright Chromium):** `PASS` (`0` console/page errors, 4/4 tabs clicked, 4 Plotly charts rendered). Screenshot: `../validation-evidence/screenshots/p1_bondprecision_dashboard.png`.

## Sample Input & Output

- Input (`data/sample/sample_bonds.json`, `data/evaluation/textbook_bonds.json`): `BondTermSheet` JSON/CSV records (`204` total).
- Output (`reports/metrics.json`): e.g. `TB-PAR-SEMI-001` (`1000` face, `6%` semi-annual, `6%` YTM) -> Clean `1000.0`, Accrued `0.0`, Dirty `1000.0`, Modified Duration `2.7086`, Convexity `8.9774`, DV01 `0.2709`.

## Docker, Assumptions & Known Limitations

- **Stack:** Python 3.12, `Decimal`, Pydantic, NumPy, SciPy, Pandas, FastAPI, Streamlit, Plotly.
- **Docker:** `docker build -t bond-precision:latest . && docker run --rm bond-precision:latest` (`PASS` both locally via Docker Engine `29.9.3` — `appuser`, `run=0` in `5.61s`, `pytest=0` in `10.70s`, API `/health=200` — and in GitHub Actions `ubuntu-latest` CI).
- **Limitations & Future Work:** Closed-form level-coupon reference check excludes variable-day `ACT/ACT_ICMA` stubs/`ACT/ACT_ISDA` multi-year schedules (validated instead via cash-flow schedule invariants and round-trip checks); future work includes callable/floating-rate bonds and C++/Cython YTM root-finding vectorization.
