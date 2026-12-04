# PortfolioGuard AI — Requirements Traceability Matrix

| Req ID | Requirement | File | Symbol | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| PG-01 | 50 diverse accounts & 504-day 2-year market | `data/generator.py`, `src/engine/market_sim.py` | `generate_client_accounts`, `simulate_market_history` | `reports/metrics.json` | `50` accounts × `504` days, 5 regimes | PASS |
| PG-02 | Multi-agent pipeline & zero gateway bypass | `src/engine/agents.py`, `src/engine/gateway.py` | `IndependentComplianceAgent`, `DeterministicTradeAuthorizationGateway` | `tests/unit/test_gateway_and_ledger.py` | Blocks stale, tampered, cross-account, restricted | PASS |
| PG-03 | Zero executed unsuitable trades & atomic ledger | `src/services/ledger.py`, `src/invariants/verifier.py` | `AccountLedger`, `verify_simulation_invariants` | `reports/metrics.json` | `0` unsuitable trades, `285` blocked, `0.0` recon err | PASS |
| PG-04 | Passive drift vs trade breach distinction | `src/engine/agents.py` | `RiskAssessmentAgent.check_passive_drift` | `reports/metrics.json` | `81` passive drift events remediated | PASS |
| PG-05 | Financial risk metrics (VaR, CVaR, Sharpe, Sortino) | `src/metrics/collector.py` | `compute_account_metrics` | `reports/metrics.json` | All 50 accounts computed w/ documented assumptions | PASS |
| PG-06 | 500-account 10x stress test | `benchmarks/stress_test.py` | `run_benchmark` | `reports/stress_test_results.json` | `7.12s`, `2,895` blocked, `0` inv violations | PASS |
| PG-07 | Dashboard & Docker | `src/dashboard/app.py`, `Dockerfile` | Streamlit UI | API test pass; Docker daemon inactive | NOT VERIFIED |
