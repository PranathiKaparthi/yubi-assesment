# Submission Header: Problem 3 — Adversarial Market-Making Agent (MarketShield)

- **Candidate Name:** Pranathi Kaparthi
- **Institution & Roll Identifier:** VIT Vellore | B.Tech Computer Science and Engineering | Roll No: 23BCT0260
- **GitHub Repository Link:** https://github.com/PranathiKaparthi/yubi-assesment
- **Submission Branch & CI Verification:** `main` ([Actions #47529516840](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47529516840); freeze via `git rev-parse HEAD` upon submission)

## 1. Problem Definition

Market makers quoting bid/ask liquidity face inventory accumulation risk, transaction costs, and adverse selection from informed toxic order flow during volatility spikes and liquidity withdrawals. MarketShield simulates a deterministic Limit Order Book (LOB) exchange with adversarial participants to evaluate inventory-aware quoting strategies under strict safety invariants.

## 2. Solution Approach with Use Case

MarketShield implements a price-time priority `LimitOrderBook` (`src/engine/order_book.py`), an account-aware `RiskManager` with emergency kill switch (`src/engine/risk_manager.py`), and three strategies (`FixedSpread`, `AdaptiveSignal` using EWMA volatility + book imbalance + toxic-flow widening, and `AvellanedaStoikov` using reservation price and optimal spread). All strategies replay identical zero-lookahead adversarial event streams containing noise takers, informed toxic takers ahead of jumps, liquidity withdrawals, sustained downtrends, and market gaps.

## 3. User Interface Design

The Streamlit + Plotly console (`src/dashboard/app.py`) renders live simulated LOB depth, mid-price vs. dynamic bid/ask quotes, cumulative net P&L after fees, inventory trajectories, strategy comparison tables, recent execution fills, invariant status, and adversarial flow intensity controls—clearly labeled as simulated data.

## 4. System Architecture & Technical Approach

Pipeline: `Adversarial Tick Stream -> Background LP + Latency-Delayed Maker Quotes -> RiskManager Pre-Trade Exposure Gate -> Price-Time Priority LOB Matching -> Cash/Inventory/5-Tick Adverse Selection Accounting -> Invariant Verifier`. An abstract `TournamentExchangeAdapter` (`src/services/tournament_adapter.py`) explicitly marks official Yubi tournament integration `AWAITING_OFFICIAL_INTEGRATION`.

## 5. Invariants, Concurrency & Edge Conditions

Verified invariants (`src/invariants/verifier.py`):
1. Zero duplicate fills (`seen_exec` set) and zero overfills (`filled_quantity <= quantity`).
2. Zero negative quantities or prices; no crossed resting book (`best_bid < best_ask`).
3. Strict FIFO price-time priority and order state-machine transitions (`ALLOWED_ORDER_TRANSITIONS`).
4. Risk limits check both current inventory AND open resting orders; kill switch blocks risk-increasing orders on loss-limit breach.
5. Exact cash + MTM equity reconciliation (`error = 0.0`) and deterministic replay under identical seeds.

## 6. Empirical Benchmarks & Performance Metrics

Measured over `2,000` adversarial ticks (`458` toxic events, `150` liquidity-withdrawal ticks, `70` shock-gap ticks):
- `FIXED_SPREAD`: Net P&L `+$62.99`, Avg |Inv| `58.81`, Max |Inv| `100` (`129` rejected orders), Max DD `-0.925%`.
- `ADAPTIVE_SIGNAL`: Net P&L **`+$803.27`**, Avg |Inv| **`8.77`**, Max |Inv| `45` (`0` rejected), Max DD `-0.142%`.
- `AVELLANEDA_STOIKOV`: Net P&L `+$380.45`, Avg |Inv| `14.36`, Max DD **`-0.063%`**; positive net P&L across all 5 out-of-sample seeds.
- **10x Stress (`20,000` ticks):** `42.54s` (`470.10 ticks/sec`, `28,064` fills), `191.18 MB` RAM, **`0` invariant violations**.
- **Tests:** `11/11` passed (`pytest`), `95.20%` backend coverage, `0` Ruff/Mypy errors, `0` CVEs.

## 7. Trade-Off Analysis & Scalability Limits

`AdaptiveSignal` captured higher P&L (`$803.27`) while `AvellanedaStoikov` achieved the lowest drawdown (`-0.063%`) via steeper variance-scaled spread widening. Retaining every historical order in Python dicts pushes 20k-tick memory to `191.18 MB`; production scale requires C++/Rust order-level arrays and periodic archiving of terminal orders.

## 8. AI Assistance Audit Log

One genuine AI-generated performance defect was detected and resolved (`docs/AI_ASSISTANCE_AUDIT.md`): `LimitOrderBook.open_orders_for()` scanned `self._orders.values()` on every tick ($O(N^2)$), causing `2,000` ticks to take `105.94s`. Adding an $O(1)$ `_open_by_participant` index cut runtime to `10.18s` (`2.96s` single-strategy `2,000` ticks — **~35.8x faster**).
