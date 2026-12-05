# PortfolioGuard AI — Autonomous Portfolio Management System

## Business Problem & Overview

Autonomous multi-agent portfolio managers must continuously analyze market regimes, optimize target weights, assess risk drift, and rebalance client accounts without ever executing an unsuitable or unauthorized trade. **PortfolioGuard AI** manages **50 independent client accounts** across a **2-year (`504` trading-day) multi-regime simulation** behind an **Independent Compliance Agent** and a **Deterministic Trade Authorization Gateway** that no agent can bypass.

> **Simulated Investment Data Notice:** All client accounts, 504-day asset prices, and returns are deterministic synthetic simulations. Compliance verification applies strictly to explicitly configured rules.

## Architecture

```mermaid
flowchart LR
    MKT[Market Simulator: 504 Trading Days] --> MA[Market Analysis Agent]
    MA --> PO[Portfolio Optimization Agent]
    MKT --> RA[Risk Assessment Agent: Passive Drift Monitor]
    PO --> REB[Rebalancing Agent: Sell-First Proposals]
    REB --> CG[Independent Compliance Agent]
    CG -->|Reject Unsuitable| REJ[Logged Rejection Explanation]
    CG -->|HMAC Auth Token| GW[Deterministic Trade Authorization Gateway]
    GW -->|Atomic Commit / Rollback| LED[Isolated Per-Account Ledger]
    LED --> MON[Metrics, Invariants & Streamlit/Plotly Console]
```

## Setup & Execution

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.lock
.venv/Scripts/python.exe -m src.main run
.venv/Scripts/python.exe -m coverage run --source=src -m pytest --junitxml=reports/test_results.xml
.venv/Scripts/python.exe -m benchmarks.performance
.venv/Scripts/python.exe -m benchmarks.stress_test
.venv/Scripts/python.exe -m streamlit run src/dashboard/app.py
```

## Key Verified Guarantees

- **Zero Executed Unsuitable Trades (`0`)** and **Zero Trade-Induced Compliance Breaches (`0`)** across all 50 accounts and 504 trading days.
- **Explicit Distinction Between Passive Drift & Trade Breaches:** Market-driven weight drift is recorded separately as `PassiveDriftEvent` (`81` events) and remediated via sell-first rebalancing proposals.
- **Cryptographic Single-Use Gateway:** Every executed trade requires a day-bound, account-bound, proposal-hash-bound HMAC `AuthorizationToken` (`PORTFOLIOGUARD_GATEWAY_SECRET` or ephemeral CSPRNG key), blocking stale authorizations, token replays, tampered signatures, and cross-account access.

## Verified Metrics, Benchmarks & Quality (`reports/metrics.json`)

- **50-Account Sample Run (`6.06s`):** `25,200` account-days, `1,283` executed trades, `285` rejected unsuitable proposals, `mean_effective_n_assets = 4.7933`, pairwise 9-asset return correlation matrix computed, `0.0` ledger reconciliation error, `0` invariant violations.
- **Throughput & 10x Stress (`reports/benchmark_results.csv`, `reports/stress_test_results.json`):** `50` accts in `4.3759s` (`5,758.79/s`); `200` accts in `2.5621s` (`39,342.75/s`); `500` accts 10x stress in **`7.7322s`** (`32,591.1 account-days/s`, `12,823` trades, `2,895` unsuitable blocked, `74.22 MB` RAM, `0` violations).
- **Tests & Quality:** `10/10` passed (`pytest`), `0` Ruff errors, `0` Mypy errors, **`94%`** backend coverage (`simulator.py` `100%`, `api/app.py` `100%`, `collector.py` `99%`, `ledger.py` `97%`), `0` Bandit findings, `0` pip-audit CVEs.
- **Dashboard UI (Playwright Chromium):** `PASS` (`0` console/page errors, 4/4 tabs clicked, 3 Plotly charts rendered). Screenshot: `../validation-evidence/screenshots/p5_portfolioguard_dashboard.png`.

## Docker, Limitations & Future Improvements

- **Stack:** Python 3.12, `Decimal`, Pydantic, NumPy, SciPy, Pandas, FastAPI, Streamlit, Plotly.
- **Docker:** `docker build -t portfolioguard-ai:latest . && docker run --rm portfolioguard-ai:latest` (`PASS` both locally via Docker Engine `29.9.3` — `appuser`, `run=0` in `9.51s`, `pytest=0` in `15.01s`, API `/health=200` — and in GitHub Actions `ubuntu-latest` CI).
- **Limitations & Future Work:** Uses simulated synthetic 5-regime asset returns rather than live brokerage OMS/market feeds; future enhancements include tax-lot accounting, multi-currency FX settlement, and Black-Litterman/mean-variance covariance optimization.
