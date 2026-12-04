# PortfolioGuard AI — Mandatory AI Assistance Audit Log

## Incident 1 — Zero Cash & Concentration Headroom Caused Daily Micro-Churn

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Designing `PortfolioOptimizationAgent` (`src/engine/agents.py`) and account profiles (`data/generator.py`).
- **Generated Implementation:** Target weights summed to `1.0 - min_cash_weight` (`0.85` invested vs `0.15` `min_cash_weight` for Conservative) and matched `max_single_asset_weight` (`0.30` vs `0.30` for Aggressive) with zero buffer, while `RiskAssessmentAgent` triggered `PASSIVE_DRIFT_CASH_FLOOR` at `1e-4` (`0.01%`).
- **Incorrect Assumption / Defect Identified:** Starting right on the compliance boundary meant any single-tick market uptick caused `cash/nav` to dip `0.01%` below `min_cash_weight`, triggering 13,831 passive drift events, 34,928 churn trades, and `204.12s` runtime (exceeding the `180s` `make run` budget under load).
- **How Discovered:** Inspected `reports/metrics.json` (`ACC-001` had `341` drift days and `714` trades in 504 days).
- **Corrected Implementation:** Added a `1%` operational cash buffer (`1 - min_cash_weight - 0.01`), `1.5%` single-asset headroom (`max_single_asset_weight - 0.015`), and `0.002` (20 bps) passive-drift trigger deadband.
- **Regression Test:** `tests/regression/test_regressions.py::test_regression_cash_buffer_prevents_daily_micro_churn`.
- **Actual Verification Result:** `src.main run` elapsed time dropped from `204.12s` to `46.10s` (`4.4x` speedup) with `0` invariant violations.
