# ValuSense AI — Requirements Traceability Matrix

| Req ID | Requirement | File | Symbol | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| VS-01 | Chronological leakage-free splits | `src/validators/input_validator.py` | `verify_chronological_no_leakage` | `tests/unit/test_valuation_and_conformal.py` | Raises on overlap | PASS |
| VS-02 | Baseline vs ML valuation | `src/engine/valuation.py` | `ValuSenseEngine` | `reports/metrics.json` | ML MAE `2.0113` < Ridge `2.2486` | PASS |
| VS-03 | 80/90/95% conformal PIs & CI distinction | `src/engine/valuation.py` | `fit_and_calibrate`, `mean_error_ci_95` | `reports/metrics.json` | In-dist 95% cov `94.98%` | PASS |
| VS-04 | Winkler score, cal error, R²/MAE/RMSE/MAPE | `src/metrics/collector.py` | `compute_valuation_metrics` | `reports/metrics.json` | ML MAE `2.0113`, MAPE `2.4404%`, In-dist MAPE `0.9958%` | PASS |
| VS-05 | OOD, unseen issuer, stale quote escalation | `src/engine/features.py` | `ood_z_distance`, `is_unseen_issuer` | `reports/metrics.json` | `ood_shock_recall = 1.0` | PASS |
| VS-06 | Invariants (ordered/finite/nonneg) | `src/invariants/verifier.py` | `verify_valuation_invariants` | `tests/integration/test_api_and_invariants.py` | `0` violations across 350 predictions | PASS |
| VS-07 | Interactive Dashboard (Playwright) & FastAPI | `src/api/app.py`, `src/dashboard/app.py` | `app`, Streamlit UI | `validation-evidence/ui_validation_report.json` | API tests pass; Live UI PASS (3 tabs, 3 charts, 0 errors) | PASS |
| VS-08 | Docker build/run | `Dockerfile` | Container | `validation-evidence/docker/project-02-valusense_docker.log`, GitHub CI `#47530131976` | Local Docker + GitHub CI `ubuntu-latest` PASS (`appuser`, `run=0`, `pytest=0`, `/health=200`) | PASS |
