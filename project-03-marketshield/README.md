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

- **10x Stress (`20,000` ticks):** `57.38s` (`348.58 ticks/sec`), `28,064` fills, `191.18 MB` RAM, `0` invariant violations.
- **Tests:** `4/4` passed (`pytest`), `0` Ruff errors, `0` Mypy errors.
