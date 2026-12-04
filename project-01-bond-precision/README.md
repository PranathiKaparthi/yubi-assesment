# BondPrecision — High-Precision Bond Pricing Engine

## Business Problem & Overview

Fixed-income valuation requires exact adherence to day-count conventions, business-day calendars, stub coupon periods, and numerical root-finding tolerances. **BondPrecision** is a deterministic, high-throughput pricing engine implementing 7 day-count conventions, 4 business-day adjustments, short/long front/back stub schedules, yield-curve interpolation (`LINEAR`, `LOG_LINEAR_DF`, `NATURAL_CUBIC_SPLINE`), safeguarded Newton-Raphson + Brent YTM root-finding (`xtol=1e-12`), Greeks (`Macaulay`, `Modified`, `Convexity`, `DV01`), and a vectorized NumPy batch engine achieving **`33.41x` speedup** on `100,000` bonds.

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
- **Sequential vs. Vectorized Batch Speedup:**
  - `1,000` bonds: `4.217s` -> `0.614s` (**`6.87x`**)
  - `10,000` bonds: `55.379s` -> `2.384s` (**`23.23x`**)
  - `100,000` bonds: `99.865s` -> **`2.989s` (`33,451.68 bonds/sec`, `33.41x` speedup)**
- **Tests:** `12/12` passed (`pytest`), `0` Ruff errors, `0` Mypy errors.
