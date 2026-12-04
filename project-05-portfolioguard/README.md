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
- **Explicit Distinction Between Passive Drift & Trade Breaches:** Market-driven weight drift is recorded separately as `PassiveDriftEvent` and remediated via sell-first rebalancing proposals.
- **Cryptographic Single-Use Gateway:** Every executed trade requires a day-bound, account-bound, proposal-hash-bound HMAC `AuthorizationToken`, blocking stale authorizations, token replays, tampered signatures, and cross-account access.
