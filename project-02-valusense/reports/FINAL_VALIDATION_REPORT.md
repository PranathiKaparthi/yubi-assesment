# ValuSense AI — Final & Mathematical Validation Report

- **Status:** **PASS** (Local Verification) | **Docker Runtime:** **NOT VERIFIED** (Daemon inactive)
- **Tests:** `6 passed, 0 failed` (`pytest`), `0` Ruff errors, `0` Mypy errors (`18` source files)
- **Data Quality (`reports/data_quality_report.json`):** `1,600/1,600` valid, `chronological_leakage_free: true`, `245` missing cells handled by train-only imputer, `584` stale quotes flagged.
- **Accuracy & Calibration (`reports/metrics.json`):**
  - Baseline Ridge (350 test): `MAE=2.2486`, `RMSE=4.5568`, `R²=0.6369`
  - Residual ML (350 test): `MAE=2.0113`, `RMSE=4.1371`, `R²=0.7007`, `OOD shock recall=1.000`
  - Exchangeable In-Dist (279 test): `MAE=0.9837`, `R²=0.7901`, `95% Emp Cov=0.9498` (`cal_err=0.0002`, Winkler `6.1912`), `90% Emp Cov=0.8746`, `80% Emp Cov=0.7384`.
- **Invariants:** `0` violations across `350` predictions (`INV-ORDERED-INTERVALS`, `INV-NONNEG-WIDTH`, `INV-FINITE-PREDICTION`).
- **Benchmarks (`reports/benchmark_results.csv`):** `350` bonds in `1.89s` (`185.16/s`); `3,500` 10x bonds in `25.02s` (`139.9/s`, `31.26 MB` RAM).
