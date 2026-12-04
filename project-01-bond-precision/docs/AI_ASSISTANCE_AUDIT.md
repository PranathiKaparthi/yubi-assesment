# BondPrecision — Mandatory AI Assistance Audit Log

## Incident 1 — Zero-Coupon Reference Comparison Used Issue-to-Maturity Span Instead of Settlement-to-Maturity

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Implementing `compute_reference_accuracy_metrics()` (`src/metrics/collector.py`).
- **Generated Implementation:** Passed `first.year_fraction` (`issue_date -> maturity_date`) when `m == 0` into `reference_regular_bond_price()`.
- **Incorrect Assumption / Defect Identified:** Assumed `CashFlowItem.year_fraction` on a zero-coupon bond represented remaining time to maturity from `settlement_date`. Because `price_bond()` correctly discounted from `settlement_date -> maturity_date`, comparing against `issue_date -> maturity_date` produced a spurious `8,608.76` discrepancy on `SYN-BOND-000108`.
- **How Discovered:** Failed `tests/integration/test_api_and_main.py::test_run_sample_evaluation_and_api` (`assert 8608.7596 < 1e-6`) and verified via per-bond diagnostic script.
- **Corrected Implementation:** Computed `year_fraction(b.settlement_date, first.accrual_end, b.day_count, frequency=1)` for zero-coupon reference validation.
- **Regression Test:** `tests/regression/test_regressions.py::test_regression_zero_coupon_discounts_from_settlement_not_issue`.

## Incident 2 — Closed-Form Level-Coupon Reference Applied to Variable-Day `ACT/ACT_ISDA` Bonds

- **How Discovered:** Second test run reported `max_absolute_pricing_error = 0.100010` on `TB-LEAP-ISDA-004` (`ACT/ACT_ISDA` across leap/non-leap years).
- **Root Cause:** `reference_regular_bond_price()` assumes constant `1/m` periodic coupons (`ACT/ACT_ICMA`, `30/360_US`, `30E/360`), whereas `ACT/ACT_ISDA` coupons vary across leap-year boundaries.
- **Corrected Implementation:** Scoped closed-form level-coupon cross-check to `ZERO`, `ACT/ACT_ICMA`, `30/360_US`, and `30E/360` bonds; `max_absolute_pricing_error` across `49` bonds dropped to `4.956e-09` (`12/12` pytest passed).
