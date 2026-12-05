# ValuSense AI — Final & Mathematical Validation Report

- **Status:** **PASS** (Local Verification, 10 Tests, Live Streamlit UI, 10x Stress, Security Audit, Clean-Env Repro, Local Docker & GitHub Actions CI)
- **Container Runtime Verification (`validation-evidence/docker/project-02-valusense_docker.log`):** Local Docker `PASS` (`valusense-ai:local`, `1377.97 MB`, `appuser`, `src.main run=0` in `14.88s`, `pytest=0` in `18.24s`, API `/health -> 200`); GitHub Actions `ubuntu-latest` CI [`#47530131976`](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47530131976) `PASS`.
- **Tests & Quality Gates (`validation-evidence/tests/project-02-valusense_junit.xml`):** `10 passed, 0 failed, 0 skipped` (`18.99s` JUnit / `pytest`), `0` Ruff errors, `0` Mypy errors (`18` source files), **`80.13%`** total coverage / **`94.07%`** backend coverage omitting UI (`valuation.py` `96.6%`, `collector.py` `98.2%`, `api/app.py` `97.1%`, `input_validator.py` `96.6%`, `features.py` `93.4%`), **`0` CVEs** (`pip-audit`).
- **Data Quality (`reports/data_quality_report.json` / `reports/metrics.json`):** `1,600/1,600` valid (`100.0%`), `chronological_leakage_free: true`, `245` missing cells handled by train-only imputer, `584` stale quotes flagged.
- **Accuracy & Calibration (`reports/metrics.json`):**
  - Baseline Ridge (350 test): `MAE=2.2486`, `RMSE=4.5568`, `MAPE=2.7225%`, `R²=0.6369`
  - Residual ML (350 test): `MAE=2.0113`, `RMSE=4.1371`, `MAPE=2.4404%`, `R²=0.7007`, `OOD shock recall=1.000`
  - Exchangeable In-Dist (279 test): `MAE=0.9837`, `MAPE=0.9958%`, `R²=0.7901`, `95% Emp Cov=94.98%`, `90% Emp Cov=87.46%`, `80% Emp Cov=73.84%`.
- **Operational & Invariants (`reports/metrics.json`):** `0` violations across `350` predictions (`INV-ORDERED-INTERVALS`, `INV-NONNEG-WIDTH`, `INV-FINITE-PREDICTION`); sample run fit `0.8166s`, inference `1.8359s` (`190.64 bonds/s`, `3.33 MB` RAM).
- **Benchmarks & 10x Stress (`reports/benchmark_results.csv`):** `350` bonds (`fit 1.0472s`, `infer 2.3638s`, `148.07 bonds/s`, `3.36 MB`); `3,500` 10x bonds (`fit 0.5703s`, `infer 18.3367s`, `190.87 bonds/s`, `31.26 MB` RAM).
- **Playwright Live UI Verification (`validation-evidence/ui_validation_report.json`):** **PASS** on port `8512` (`3` tabs clicked, `3` Plotly charts rendered, `9` KPI metrics matched `metrics.json`, `0` console/page errors, screenshot `validation-evidence/screenshots/p2_valusense_dashboard.png`).
