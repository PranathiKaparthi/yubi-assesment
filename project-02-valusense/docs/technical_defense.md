# ValuSense AI — Technical Defense Guide (50 Questions & Worked Example)

## 1. 30-Second Summary & Worked Example

ValuSense AI prices illiquid bonds using a leakage-free `Ridge + HistGradientBoostingRegressor` residual architecture paired with adaptive split-conformal prediction intervals (`80%`, `90%`, `95%`), achieving `0.9837` in-distribution MAE, `94.98%` empirical 95% coverage (`0.0002` calibration error), `100%` shock OOD recall, and `0` invariant violations.

**Worked Example:** `TST-00000` (shock regime, stale quote) receives Ridge baseline `86.38`, ML point estimate `84.03`, 95% PI `[81.33, 86.73]`, `is_ood=True`, `stale_quote=True`, and `human_review_recommended=True`.

## 2. 50 Technical Defense Questions & Grounded Answers

1. **Why `Ridge + HGBR` instead of pure `HGBR`?** Pure `HGBR` clipped flat on `+420 bps` OOD spread shocks (`MAE 3.0194` vs `Ridge 2.2486`); residual boosting retains linear extrapolation while capturing nonlinear convexity (`MAE 2.0113`).
2. **How do you prevent look-ahead leakage?** `verify_chronological_no_leakage()` asserts `max(train.observation_date) < min(cal) < min(test)`; `TrainingFeaturePipeline.fit()` fits imputer/scaler strictly on `train`.
3. **Why split-conformal instead of parametric Gaussian intervals?** Bond residuals are heteroscedastic across illiquidity and non-Gaussian; split-conformal provides distribution-free finite-sample coverage guarantees under exchangeability.
4. **How do intervals adapt to illiquidity?** Nonconformity scores $s_i = |y_i - \hat{y}_i| / \hat{\sigma}(x_i)$ normalize by `_illiquidity_scale(obs)`, widening intervals automatically for stale/infrequently traded bonds.
5. **What is the difference between `intervals["95%"]` and `mean_error_ci_95`?** `intervals["95%"]` is a prediction interval for an individual bond's future observed price; `mean_error_ci_95` is a confidence interval for the model's mean calibration bias parameter.
6. **What happens when exchangeability fails during market shocks?** Empirical 95% coverage drops from `94.98%` (in-distribution) to `87.14%` (all test with shocks), while the OOD gate flags `100%` of shock bonds (`ood_shock_recall=1.0`) for human review.
7. **How is the finite-sample conformal quantile computed?** `q_level = min(1.0, math.ceil((n_cal + 1) * conf) / n_cal)` using `np.quantile(..., method="higher")`.
8. **How are nested bounds guaranteed?** Because $q_{0.95} \ge q_{0.90} \ge q_{0.80} \ge 0$ on the same positive scale factor, `lower_95 <= lower_90 <= lower_80 <= point <= upper_80 <= upper_90 <= upper_95` holds mathematically and is checked per prediction.
9. **What triggers `human_review_recommended`?** Any of: `ood_z_distance > 3.2`, `unseen_issuer`, `quote_age_days > 14`, missing spread/bid-ask features, or `trade_count_30d == 0`.
10. **How does the Winkler interval score work?** `winkler_interval_score()` penalizes wide intervals `(u - l)` plus `(2/alpha)` times the miss distance outside `[l, u]`.
11–50. **Additional Defense Topics (Summary of Verified Source Behavior):**
- **Comparables (`find_comparables`):** Standardized Euclidean distance on train matrix plus `+1.5` cross-sector penalty (`k=3`).
- **Missing Data:** `SimpleImputer(strategy="median")` fit on train only + explicit binary missingness indicator features (`missing_spread_flag`, `missing_bid_ask_flag`).
- **Insufficient Calibration Guard:** `fit_and_calibrate` raises `ValueError` if `len(cal_obs) < min_calibration_samples` (20).
- **Zero-TSS Guard in R²:** Returns `None` when `TSS <= 1e-12`.
- **Feature Explanations (`_explain_batch`):** Single batched `(N*13, 13)` perturbation matrix evaluating change vs training feature medians.
- **10x Bottleneck:** Tree traversal across `N*13` perturbed rows (`18.34s` for 3,500 bonds); in production, replace perturbation attribution with TreeSHAP and vectorize comparable indexing via FAISS/KDTree.
- **Concurrency & Stateless Inference:** FastAPI `/value` performs read-only inference on fitted immutable sklearn/NumPy arrays; schema validation blocks NaN/Inf and inverted dates.
- **Live Modification (Add Sector One-Hot / Macro Spreads):** Append features to `FEATURE_NAMES` and `extract_raw_feature_row()`, re-run `fit_and_calibrate()` on chronological splits, and re-verify `INV-ORDERED-INTERVALS` + coverage.
