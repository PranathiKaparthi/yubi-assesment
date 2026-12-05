# BondPrecision — Technical Defense Guide (50 Questions & Worked Example)

## 1. Summary & Worked Example

BondPrecision is a deterministic fixed-income valuation engine supporting 7 day-count conventions, 4 holiday calendars, short/long stub schedules, 3 yield-curve interpolators, safeguarded Newton-Raphson + Brent (`disp=False`) YTM solving (`1e-12` tolerance), analytical Greeks, and a vectorized NumPy batch engine delivering a **`41.00x` speedup** on `100,000` bonds (`1.99s` vs `81.45s`, `50,333 bonds/s`) while matching an independent 50-digit `Decimal` reference calculator to **`4.956e-09`**.

**Worked Example (`TB-PAR-SEMI-001`):** Face `1000`, Coupon `6%` semi-annual, Issue `2024-01-15`, Settle `2025-01-15`, Maturity `2028-01-15`, YTM `6%` -> Accrued `0.00000000`, Clean `1000.00000000`, Dirty `1000.00000000`, Modified Duration `2.7086`, Convexity `8.9774`, DV01 `0.2709`.

## 2. 50 Technical Defense Questions & Grounded Answers

1. **Why combine Newton-Raphson with `brentq` in `solve_ytm()`?** Newton-Raphson converges quadratically in ~4 iterations when smooth, while `brentq` guarantees convergence inside `[-0.95, 5.0]` (`1 + y/m > 0`) if Newton steps leave the domain.
2. **How is `Decimal` used vs `float64`?** Contractual cash flows, coupon amounts, accrued interest, and clean/dirty prices are quantized in `Decimal("0.00000001")`; batch matrix exponentiation uses `float64` (`1 + y/m > 0` domain-guarded) for `41.00x` throughput, verified to `4.956e-09` against 50-digit `Decimal`.
3. **How do you distinguish demand elasticity from duration?** Modified duration measures $-\frac{1}{P}\frac{dP}{dy}$ (rate sensitivity), whereas `compute_demand_elasticity()` models investor demand $Q(P) = Q_0 (P/\text{Face})^{\varepsilon_d}$ (`eps_d = %dQ / %dP`).
4. **How do you handle leap years and Feb EOM?** `ACT/ACT_ISDA` splits spans across year boundaries dividing by `366` vs `365`; `30/360_US` applies the ISDA Feb 28/29 EOM adjustment (`is_end_of_february`).
5. **What caused the `8608.76` zero-coupon reference error during testing?** `collector.py` initially passed `issue->maturity` `year_fraction` instead of `settlement->maturity` into `reference_regular_bond_price()`, caught and fixed with a regression test.
6–50. **Core Defense Summary:** Covers `SHORT_FRONT`/`LONG_FRONT`/`SHORT_BACK`/`LONG_BACK` stub boundaries, `MODIFIED_FOLLOWING` month-rollover guard, `LOG_LINEAR_DF` positivity preservation, `NATURAL_CUBIC_SPLINE` `bc_type="natural"`, 5 invariant checks per bond, `brentq` non-convergence status reporting, `tracemalloc` overhead on 100k object allocations, and C++/Numba path for 10M+ real-time curves.
