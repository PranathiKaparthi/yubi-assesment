# MarketShield — Adversarial Market-Making Agent

## Business Problem & Overview

Electronic market makers face severe adverse selection when informed or toxic traders pick off stale quotes ahead of price jumps, liquidity withdrawals, and volatility spikes. **MarketShield** implements a deterministic event-driven Limit Order Book (LOB) exchange simulator, real-time inventory/loss/kill-switch risk management, and three market-making strategies (`FixedSpread`, `AdaptiveSignal`, and `AvellanedaStoikov`) tested under identical adversarial regimes.

> **Simulation & Tournament Notice:** All trading executes inside the deterministic local LOB simulator. Official Yubi tournament integration (`src/services/tournament_adapter.py`) is marked `AWAITING_OFFICIAL_INTEGRATION` (`NotImplementedError` if called); no endpoints or rules were invented.

## Architecture

```mermaid
flowchart LR
    A[Adversarial Event Stream] --> B[Limit Order Book: Price-Time Priority]
    B --> C[Real-Time Accounting & Adverse Selection Tracker]
    C --> D[Risk Manager: Exposure, Stale Guard, Kill Switch]
    D --> E[Strategy: Fixed / Adaptive / Avellaneda-Stoikov]
    E -->|Latency Queue| D
    D --> B
    B --> F[Invariant Verifier & Metrics Engine]
    F --> G[FastAPI & Streamlit/Plotly Console]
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

## Measured Strategy Comparison (`2,000` Adversarial Ticks, `reports/metrics.json`)

| Strategy | Net P&L (After Fees) | Avg |Inventory| | Max |Inventory| | Max Drawdown | Fills | Rejected Orders | Invariant Violations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FIXED_SPREAD` | +\$62.99 | 58.81 | 100 (100% limit) | -0.925% | 2,606 | 129 | **0** |
| `ADAPTIVE_SIGNAL` | **+\$803.27** | **8.77** | **45** | -0.142% | 2,377 | 0 | **0** |
| `AVELLANEDA_STOIKOV` | +\$380.45 | 14.36 | 46 | **-0.063%** | 2,645 | 0 | **0** |

- **Benchmarks (`reports/benchmark_results.csv`):** `2,000` ticks in `2.9616s` (`675.31 ticks/s`, `18.48 MB`); `20,000` ticks (10x stress) in **`42.5444s`** (`470.10 ticks/s`), `28,064` fills, `191.18 MB` RAM, `0` invariant violations.
- **Tests & Quality:** `11/11` passed (`pytest`), `0` Ruff errors, `0` Mypy errors, **`95%`** backend coverage (`risk_manager.py` `100%`, `strategies.py` `100%`, `order_book.py` `97%`, `adversarial_sim.py` `97%`), `0` Bandit Med/High findings, `0` pip-audit CVEs.
- **Dashboard UI (Playwright Chromium):** `PASS` (`0` console/page errors, 4/4 tabs clicked, 4 Plotly charts rendered). Screenshot: `../validation-evidence/screenshots/p3_marketshield_dashboard.png`.

## Sample Input & Output

- Input (`data/sample/sample_market_events.json`): `2,000` deterministic `MarketTickEvent` records across `NORMAL`, `TOXIC_INFORMED_BURST`, `LIQUIDITY_WITHDRAWAL_VOL_SPIKE`, `SUSTAINED_DOWNTREND`, and `MARKET_GAP_SHOCK`.
- Output (`reports/metrics.json`): per-strategy P&L, Sharpe/Sortino, max drawdown, 5-tick adverse selection cost, 5-seed OOS distribution, and `0` invariant violations across all checked runs.

## Docker, Assumptions & Limitations

- **Stack:** Python 3.12, Pydantic, NumPy, Pandas, FastAPI, Streamlit, Plotly.
- **Docker:** `docker build -t marketshield:latest . && docker run --rm marketshield:latest` (`PASS` both locally via Docker Engine `29.9.3` — `appuser`, `run=0` in `19.68s`, `pytest=0` in `23.56s`, API `/health=200` — and in GitHub Actions `ubuntu-latest` CI).
- **Limitations & Future Work:** All fills reflect synthetic LOB simulation rather than live exchange execution; `OfficialYubiTournamentAdapterStub` awaits the official tournament API specification; for 1M+ tick memory efficiency, archive terminal orders out of `self._orders`.
