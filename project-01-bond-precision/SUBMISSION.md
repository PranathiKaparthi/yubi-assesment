# Submission Header: Problem 1 — High-Precision Bond Pricing Engine (BondPrecision)

- **Candidate Name:** Pranathi Kaparthi
- **Institution & Roll Identifier:** VIT Vellore | B.Tech Computer Science and Engineering | Roll No: 23BCT0260
- **GitHub Repository Link:** https://github.com/PranathiKaparthi/yubi-assesment
- **Submission Branch & CI Verification:** `main` ([Actions #47529516840](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47529516840); freeze via `git rev-parse HEAD` upon submission)

## 1. Problem Definition

Institutional fixed-income valuation demands sub-nanocent numerical precision across diverse day-count conventions, business-day holiday calendars, irregular stub coupon schedules, and YTM root-finding, while scaling to 100,000-bond batch portfolios within strict runtime budgets.

## 2. Solution Approach with Use Case

BondPrecision separates exact contractual schedule generation (`Decimal` cash flows, 7 day-count variants, 4 holiday calendars, short/long front/back stubs) from high-throughput valuation (`YTM_FLAT`, `MARKET_PRICE_TO_YTM`, and `YIELD_CURVE_{LINEAR,LOG_LINEAR_DF,NATURAL_CUBIC_SPLINE}`). An independent 50-digit `Decimal` bisection reference calculator cross-checks pricing, accrued interest, duration, convexity, and YTM. Demand elasticity is modeled explicitly via $Q(P) = Q_0 (P / \text{Face})^{\varepsilon_d}$, strictly separated from Modified Duration.

## 3. User Interface Design

The Streamlit + Plotly dashboard (`src/dashboard/app.py`) provides an interactive bond calculator, cash-flow schedule table, clean/dirty/accrued/YTM/Greeks KPIs, price-vs-yield and demand-schedule curves, zero-rate yield-curve interpolator with parallel shift slider, benchmark speedup charts, invariant audit view, and real JSON/CSV exports.

## 4. System Architecture & Technical Approach

Pipeline: `JSON/CSV Validator -> HolidayCalendar & Stub Schedule -> Day-Count Engine -> Safeguarded Newton-Raphson + Brent YTM Solver (1e-12 tol) -> Vectorized NumPy Batch Engine -> Independent 50-Digit Reference & Invariant Verifier -> FastAPI & Streamlit`.

## 5. Invariants, Concurrency & Edge Conditions

Verified invariants across all priced bonds (`src/invariants/verifier.py`):
1. `Dirty Price == Clean Price + Accrued Interest` (`<= 1e-6`).
2. Principal repayment reconciles exactly to `face_value`; zero duplicate accrual dates.
3. Nonnegative prices and strict price-yield monotonicity (`P(y + 10bps) < P(y)`).
4. Price-to-yield-to-price round trips within `1e-8`.
5. Tested on leap years (`2024-02-29`), Feb EOM, zero-coupon, negative yields (`-1.5%`), settlement at maturity, missing/NaN fields, and duplicate IDs.

## 6. Empirical Benchmarks & Performance Metrics

Measured on AMD Ryzen AI 5 330 (8 logical cores, 15.29 GB RAM, Python 3.12.13):
- **Sample Evaluation (`204` bonds):** `0.8734s` kernel (`233.57 bonds/s`), `0` invariant violations across `1,020` checks.
- **50-Digit Reference Cross-Check (`49` regular/zero bonds):** Mean Abs Error **`2.553e-09`**, Max Abs Error **`4.956e-09`**, Max Yield Error **`1e-12`**, Accrued Error **`0.0`**, Cash-Flow Reconciliation Error **`0.0`**.
- **Batch Speedup (Sequential Scalar vs. Optimized Vectorized):**
  - `1,000` bonds: `4.68s` -> `0.26s` (**`18.06x`**)
  - `10,000` bonds: `46.81s` -> `2.40s` (**`19.54x`**)
  - `100,000` bonds: `81.45s` -> **`1.99s` (`50,332.88 bonds/sec`, `41.00x` speedup)**
- **Tests:** `16/16` passed (`pytest`), `95.51%` backend coverage, `0` Ruff/Mypy errors, `0` CVEs.

## 7. Trade-Off Analysis & Scalability Limits

`price_batch_vectorized_fast()` groups regular/zero-coupon bonds by `(frequency, remaining_periods)` to price in NumPy float64 matrices (`41.00x` faster, `78.41 MB` vs. `3,124.16 MB`), trading explicit stub-calendar granularity for portfolio-level speed while scalar `price_bond()` preserves full `Decimal` contractual schedules.

## 8. AI Assistance Audit Log

Two genuine AI-generated defects were caught and fixed (`docs/AI_ASSISTANCE_AUDIT.md`):
1. `src/metrics/collector.py` passed `first.year_fraction` (`issue -> maturity`) instead of `year_fraction(settlement, maturity)` for zero-coupon reference checks (`max_err = 8608.76`); fixed to compute settlement-to-maturity fraction.
2. `collector.py` compared variable-day `ACT/ACT_ISDA` coupon bonds against a level `1/m` reference formula (`0.10` error on `100k` face value); scoped closed-form level-coupon check appropriately (`max_err = 4.956e-09`).
