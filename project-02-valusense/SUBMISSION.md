# Submission Header: Problem 2 — Illiquid Asset Valuation & Uncertainty Calibration (ValuSense AI)

- **Candidate Name:** Pranathi Kaparthi
- **Institution & Roll Identifier:** VIT Vellore | B.Tech Computer Science and Engineering | Roll No: 23BCT0260
- **GitHub Repository Link:** https://github.com/PranathiKaparthi/yubi-assesment
- **Submission Branch & CI Verification:** `main` ([Actions #47529516840](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47529516840); freeze via `git rev-parse HEAD` upon submission)

## 1. Problem Definition

Illiquid fixed-income instruments suffer from sparse trades, stale quotes, and missing market spreads, making uncalibrated point valuations dangerous. ValuSense AI estimates fair prices alongside calibrated `80%`, `90%`, and `95%` prediction intervals, comparable asset matches, feature attributions, and automatic human-review escalation under distribution shift.

## 2. Solution Approach with Use Case

ValuSense AI enforces strict chronological separation (`max(train) < min(cal) < min(test)`) and training-only median imputation/scaling (`TrainingFeaturePipeline`). A linear `Ridge` baseline captures smooth yield-spread extrapolation, while a `HistGradientBoostingRegressor` models nonlinear duration-by-spread and illiquidity residuals (`Ridge + HGBR`). An adaptive split-conformal calibrator computes normalized nonconformity quantiles on the held-out calibration split, scaling intervals by illiquidity/staleness and widening `1.25x` for OOD/unseen-issuer detections.

*Use Case:* When valuing a BB-rated bond that has not traded in 45 days from an unseen issuer (`ISS-UNSEEN-77`), ValuSense outputs the fair price estimate, top 3 comparable bonds, local feature attributions, nested `80%/90%/95%` prediction intervals, and flags `HUMAN_REVIEW_RECOMMENDED` (`UNSEEN_ISSUER`, `STALE_QUOTE`).

## 3. User Interface Design

The Streamlit + Plotly dashboard (`src/dashboard/app.py`) provides an interactive asset pricer with OOD/stale warnings, top feature contribution bar charts, comparable instrument tables, actual-vs-predicted scatter plots, residual histograms, calibration coverage vs. nominal tables, model comparison metrics, and downloadable JSON reports—all explicitly bannered as synthetic evaluation data.

## 4. System Architecture & Technical Approach

Pipeline: `Validation & Leakage Check -> Training-Only Imputer/Scaler -> Ridge + HGBR Residual Model -> Split-Conformal Calibrator -> OOD/Stale Escalation -> Invariant Verifier -> FastAPI (/value, /metrics) & Streamlit UI`. Prediction intervals for individual asset values are explicitly distinguished from the 95% confidence interval on calibration mean residual bias.

## 5. Invariants, Concurrency & Edge Conditions

Verified invariants:
1. Strict chronological ordering (`verify_chronological_no_leakage` blocks overlapping dates).
2. Minimum calibration sample gate (`min_calibration_samples=20`).
3. Nested ordered finite intervals (`lower_95 <= lower_90 <= lower_80 <= point <= upper_80 <= upper_90 <= upper_95`).
4. Nonnegative widths and finite predictions; NaN/Inf/inverted maturity dates rejected at ingestion.
5. OOD distance (`z > 3.2`), unseen issuers, stale quotes (`> 14d`), and missing key spreads automatically trigger `human_review_recommended`.

## 6. Empirical Benchmarks & Performance Metrics

Measured on synthetic illiquid corporate bond splits (`900` train / `350` cal / `350` test):
- **All Test (`350` bonds, incl. shocks & unseen issuers):** `Ridge` baseline MAE `2.2486`, R² `0.6369` vs. `Ridge+HGBR` MAE **`2.0113`**, RMSE `4.1371`, R² **`0.7007`**, OOD shock recall **`1.000`**.
- **Exchangeable In-Distribution Subset (`279` bonds):** MAE **`0.9837`**, R² **`0.7901`**, `95%` empirical coverage **`94.98%`** (cal error `0.0002`, Winkler score `6.1912`), `90%` **`87.46%`**, `80%` **`73.84%`**.
- **Inference Throughput:** `350` bonds (`fit 1.05s`, `infer 2.36s`, `148.07 bonds/s`, `3.36 MB` RAM); `3,500` 10x bonds (`fit 0.57s`, `infer 18.34s`, `190.87 bonds/s`, `31.26 MB` RAM).
- **Tests:** `10/10` passed (`pytest`), `94.07%` backend coverage, `0` Ruff/Mypy errors, `0` CVEs, `0` invariant violations.

## 7. Trade-Off Analysis & Scalability Limits

Pure `HistGradientBoostingRegressor` cannot extrapolate beyond training target ranges under extreme credit-spread shocks; pairing `Ridge` with `HGBR` residuals retains smooth extrapolation while capturing nonlinear convexity. Split-conformal coverage assumes exchangeability (`94.98%` in-distribution vs. `87.14%` under shocks), requiring OOD escalation rather than blind automation during regime shifts.

## 8. AI Assistance Audit Log

Two genuine AI-generated defects were caught and resolved (`docs/AI_ASSISTANCE_AUDIT.md`):
1. Standalone `HGBR` underperformed `Ridge` on OOD spread shocks (`MAE 3.0194` vs. `2.2486`) due to tree leaf clipping; replaced with `Ridge + HGBR` residual boosting (`MAE 2.0113`).
2. Per-row perturbation explanations (`13 * N` individual `.predict()` calls) caused Hypothesis deadline timeouts (`3.45s` on first call) and slow batch inference; vectorized into a single matrix `.predict()` call (`1.84s` for 350 bonds).
