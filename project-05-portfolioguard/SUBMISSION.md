# Submission Header: Problem 5 — Autonomous Portfolio Management System (PortfolioGuard AI)

- **Candidate Name:** Pranathi Kaparthi
- **Institution & Roll Identifier:** VIT Vellore | B.Tech Computer Science and Engineering | Roll No: 23BCT0260
- **GitHub Repository Link:** https://github.com/PranathiKaparthi/yubi-assesment
- **Submission Branch & CI Verification:** `main` ([Actions #47529516840](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47529516840); freeze via `git rev-parse HEAD` upon submission)

## 1. Problem Definition

Autonomous multi-agent portfolio management must balance market analysis, portfolio optimization, risk monitoring, and rebalancing across heterogeneous client mandates without ever executing unsuitable, unauthorized, or duplicate trades—even under market crashes, missing quotes, or adversarial agent outputs.

## 2. Solution Approach with Use Case

PortfolioGuard AI orchestrates five specialized agents (`MarketAnalysisAgent`, `PortfolioOptimizationAgent`, `RiskAssessmentAgent`, `RebalancingAgent`, `IndependentComplianceAgent`) over a 504-trading-day (2-year) 5-regime market simulation managing 50 independent client accounts. No agent can touch an account ledger directly; every trade must pass `IndependentComplianceAgent` and obtain a single-use, day-bound, account-bound HMAC `AuthorizationToken` from `DeterministicTradeAuthorizationGateway` before atomic ledger execution.

## 3. User Interface Design

The Streamlit + Plotly dashboard (`src/dashboard/app.py`) renders a 50-account overview with risk-profile filtering, risk-return scatter and drawdown histograms, individual account drill-downs vs. the 60/40 benchmark, transaction histories, rejected-proposal compliance logs, 500-account stress metrics, and CSV downloads—prominently labeled as simulated investment data.

## 4. System Architecture & Technical Approach

Pipeline: `Market Simulator -> Market Analysis -> Portfolio Optimization -> Risk Assessment (Passive Drift) -> Sell-First Rebalancing -> Independent Compliance Agent -> HMAC Trade Authorization Gateway -> Atomic Per-Account Ledger -> Invariant Verifier & Console`. Passive market-driven weight drift is explicitly tracked as `PassiveDriftEvent` and remediated via trim proposals, cleanly separated from trade-induced compliance breaches.

## 5. Invariants, Concurrency & Edge Conditions

Verified invariants (`src/invariants/verifier.py`):
1. `0` executed unsuitable trades and `0` unauthorized trades.
2. `0` cross-account isolation violations (`AccountLedger` rejects mismatched `account_id`).
3. `0` duplicate transactions (`idempotency_key` deduplication verified under 8-thread contention).
4. `0` negative cash/holding balances (atomic rollback on error) and `0.0` cash reconciliation error.
5. Stale authorization tokens (`day_index != current_day`), tampered HMAC signatures, missing market quotes, and mid-simulation profile tightenings (`ACC-002` at day 252) handled safely.

## 6. Empirical Benchmarks & Performance Metrics

Measured on AMD Ryzen AI 5 330 (8 logical cores, 15.29 GB RAM, Python 3.12.13):
- **50 Accounts × 504 Trading Days (`25,200` account-days):** `4.88s` (`5,160.15 account-days/sec`), `1,283` executed trades, `285` unsuitable rogue proposals blocked, `81` passive drift events remediated, `7.74 MB` peak RAM, **`0` invariant violations**.
- **200 Accounts × 504 Days:** `2.56s` (`39,342.75 account-days/sec`), `1,155` unsuitable proposals blocked, `0` invariant violations.
- **500 Accounts × 504 Days (10x Stress, `252,000` account-days):** **`7.73s` (`32,591.10 account-days/sec`)**, `12,823` trades, `2,895` unsuitable proposals blocked, `74.22 MB` RAM, **`0` invariant violations**.
- **Tests:** `10/10` passed (`pytest`), `93.95%` backend coverage, `0` Ruff/Mypy errors, `0` CVEs.

## 7. Trade-Off Analysis & Scalability Limits

In-memory isolated `AccountLedger` objects deliver `35k+ account-days/sec` at 500 accounts; scaling to 50,000+ accounts or multi-process workers would require partitioning accounts across distributed worker shards backed by PostgreSQL ACID transactions and persistent HMAC replay stores.

## 8. AI Assistance Audit Log

One genuine AI-generated defect was caught and fixed (`docs/AI_ASSISTANCE_AUDIT.md`): target allocations originally sat directly on `min_cash_weight` and `max_single_asset_weight` boundaries with a `1e-4` drift trigger, causing `13,831` passive drift events, `34,928` churn trades, and `204.12s` runtime. Adding `1%` cash and `1.5%` concentration headroom plus a `20 bps` deadband cut runtime to `4.88s` kernel (**~41.8x faster**).
