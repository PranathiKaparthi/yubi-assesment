# ValuSense AI — Illiquid Asset Valuation & Uncertainty Calibration

## Business Problem & Overview

Illiquid corporate bonds and private credit instruments trade infrequently, leaving market quotes stale or missing. Point predictions alone mislead risk desks unless accompanied by calibrated uncertainty intervals and out-of-distribution (OOD) escalation warnings.

**ValuSense AI** estimates fair values for illiquid fixed-income assets using a leakage-free chronological pipeline (`train -> calibration -> test`), combining a Ridge baseline, a residual-boosted ML engine (`Ridge + HistGradientBoostingRegressor`), and heteroscedastic split-conformal prediction intervals at `80%`, `90%`, and `95%`.

> **Synthetic Data Notice:** All evaluation datasets are reproducible synthetic illiquid bond observations. Synthetic coverage does not prove real-market valuation accuracy.

## Architecture

```mermaid
flowchart LR
    A[Chronological Data & Stale/Missing Validation] --> B[Leakage Guard: max train < min cal < min test]
    B --> C[Training-Only Imputer & StandardScaler]
    C --> D[Ridge Baseline + HGBR Residual Booster]
    C --> E[Comparable Instrument Matcher]
    D --> F[Split-Conformal Calibrator on Cal Split]
    F --> G[OOD Distance + Stale Quote + Missingness Gate]
    G --> H[Invariant Verifier: Ordered Nested Intervals]
    H --> I[FastAPI & Streamlit/Plotly Dashboard]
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

## Measured Results (`reports/metrics.json`)

| Model / Subset | N | MAE | RMSE | MAPE | R² | 95% Emp. Cov |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Ridge Baseline (All Test)** | 350 | 2.2486 | 4.5568 | 2.7225% | 0.6369 | N/A |
| **ML Residual Booster (All Test w/ Shocks)** | 350 | **2.0113** | **4.1371** | **2.4404%** | **0.7007** | 87.14% |
| **ML Residual Booster (In-Distribution)** | 279 | **0.9837** | **1.2264** | **0.9958%** | **0.7901** | **94.98%** |

- **OOD / Shock Recall:** `1.000` (`100%` of shock observations flagged `human_review_recommended`).
- **Invariant Violations:** `0` across all predictions (`INV-ORDERED-INTERVALS`, `INV-NONNEG-WIDTH`, `INV-FINITE-PREDICTION`).
- **Tests & Quality:** `10/10` passed (`pytest`), `0` Ruff errors, `0` Mypy errors, **`94%`** backend coverage (`valuation.py` `97%`, `collector.py` `98%`), `0` Bandit Med/High findings, `0` pip-audit CVEs.
- **Benchmarks (`reports/benchmark_results.csv`):** `350` bonds inference in `2.3638s` (`148.07 bonds/s`, `3.36 MB`); `3,500`-bond 10x inference in **`18.3367s`** (`190.87 bonds/s`, `31.26 MB` RAM).
- **Dashboard UI (Playwright Chromium):** `PASS` (`0` console/page errors, 3/3 tabs clicked, 3 Plotly charts rendered). Screenshot: `../validation-evidence/screenshots/p2_valusense_dashboard.png`.

## Sample Input & Output

- Input (`data/sample/sample_illiquid_bonds.json`): chronological `BondObservation` records (`train`, `cal`, `test`) with optional missing spreads and `is_shock_regime`.
- Output (`reports/metrics.json`): e.g. `TST-00000` -> Baseline `86.3835`, ML Fair Value `84.0324`, 95% PI `[81.333, 86.7318]`, `is_ood=true`, `human_review_recommended=true`.

## Docker & Technology Stack

- **Stack:** Python 3.12, Pydantic, Scikit-learn (`Ridge` + `HistGradientBoostingRegressor`), NumPy, FastAPI, Streamlit, Plotly.
- **Docker:** `docker build -t valusense-ai:latest . && docker run --rm valusense-ai:latest` (`PASS` both locally via Docker Engine `29.9.3` — `appuser`, `run=0` in `14.88s`, `pytest=0` in `18.24s`, API `/health=200` — and in GitHub Actions `ubuntu-latest` CI).

## Assumptions, Limitations & Future Improvements

- Split-conformal coverage guarantees hold under exchangeability; during severe market shocks or unseen-issuer shifts, empirical 95% coverage drops from `94.98%` to `87.14%`, which is explicitly caught by the OOD detector (`human_review_recommended=True`).
- **Future Improvements:** Replace perturbation-based local explanations with TreeSHAP and vectorize comparable retrieval using ANN indexing (`FAISS`/KD-tree) for 100k+ bond universes.
