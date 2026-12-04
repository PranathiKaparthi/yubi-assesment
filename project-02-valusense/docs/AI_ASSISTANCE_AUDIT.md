# ValuSense AI — Mandatory AI Assistance Audit Log

## Incident 1 — Tree-Model Extrapolation Failure Under Credit-Spread Shocks

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Implementing ML valuation engine (`src/engine/valuation.py`).
- **Generated Implementation:** Standalone `HistGradientBoostingRegressor` trained directly on bond prices.
- **Incorrect Assumption / Defect Identified:** Assumed HGBR would outperform `Ridge` on all splits. Because the held-out test set includes extreme `+420 bps` spread shocks and unseen issuers, tree leaves clipped flat at training range limits, yielding `MAE = 3.0194` vs `Ridge` baseline `MAE = 2.2486`.
- **How Discovered:** Failed `tests/integration/test_api_and_invariants.py::test_sample_evaluation_and_api` (`assert 3.0194 < 2.2486`).
- **Root Cause:** Decision-tree ensembles cannot extrapolate linear yield-spread slopes outside training support.
- **Corrected Implementation:** Switched to residual boosting (`Ridge` for linear trend extrapolation + `HistGradientBoostingRegressor` on training residuals for nonlinear convexity/illiquidity), dropping test MAE to `2.0113` (`R² = 0.7007`).
- **Actual Verification Result:** Passed (`6 passed` in `pytest`).

## Incident 2 — Unbatched Perturbation Explanations Caused Timeout / Slowdown

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Implementing local feature contribution explanations in `ValuSenseEngine.predict()`.
- **Generated Implementation:** `_explain_features()` looped over 13 features per observation calling `self.ml_model.predict(perturbed[None, :])`.
- **How Discovered:** Hypothesis `DeadlineExceeded` (`3447ms > 200ms`) and slow 3,500-bond benchmark execution.
- **Corrected Implementation:** Vectorized into `_explain_batch()` constructing one `(N * 13, 13)` NumPy matrix and invoking `.predict()` once (`1.84s` for 350 bonds).
