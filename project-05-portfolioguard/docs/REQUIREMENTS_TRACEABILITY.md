# PortfolioGuard AI — Requirements Traceability Matrix

| Req ID | Requirement | File | Symbol | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| PG-01 | 50 diverse accounts & 504-day 2-year market | `data/generator.py`, `src/engine/market_sim.py` | `generate_client_accounts`, `simulate_market_history` | `reports/metrics.json` | `50` accounts × `504` days, 5 regimes | PASS |
| PG-02 | Multi-agent pipeline & zero gateway bypass | `src/engine/agents.py`, `src/engine/gateway.py` | `IndependentComplianceAgent`, `DeterministicTradeAuthorizationGateway` | `tests/unit/test_gateway_and_ledger.py` | Blocks stale, tampered, cross-account, restricted | PASS |
| PG-03 | Zero executed unsuitable trades & atomic ledger | `src/services/ledger.py`, `src/invariants/verifier.py` | `AccountLedger`, `verify_simulation_invariants` | `reports/metrics.json` | `0` unsuitable trades, `285` blocked, `0.0` recon err | PASS |
| PG-04 | Passive drift vs trade breach distinction | `src/engine/agents.py` | `RiskAssessmentAgent.check_passive_drift` | `reports/metrics.json` | `81` passive drift events remediated | PASS |
| PG-05 | Financial risk metrics (VaR, CVaR, Sharpe, Sortino, HHI, correlation matrix) | `src/metrics/collector.py` | `compute_account_metrics`, `compute_aggregate_metrics` | `reports/metrics.json` | All 50 accounts + 9-asset correlation matrix & `mean_effective_n_assets=4.7933` | PASS |
| PG-06 | 500-account 10x stress test | `benchmarks/stress_test.py` | `run_benchmark` | `reports/stress_test_results.json` | `7.73s` (`32,591 acct-days/s`), `2,895` blocked, `74.22 MB` RAM, `0` inv violations | PASS |
| PG-07 | Interactive Dashboard (Playwright) & Docker | `src/dashboard/app.py`, `Dockerfile` | Streamlit UI & Container | `validation-evidence/docker/project-05-portfolioguard_docker.log`, `ui_validation_report.json` | Live UI PASS (4 tabs, 3 charts, 0 errors); Local Docker + GitHub CI PASS (`appuser`, `run=0`, `pytest=0`, `/health=200`) | PASS |
