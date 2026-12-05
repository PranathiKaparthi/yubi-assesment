# MarketShield — Requirements Traceability Matrix

| Req ID | Requirement | File | Symbol | Evidence | Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| MS-01 | Price-time priority LOB, amend/cancel, partial fills | `src/engine/order_book.py` | `LimitOrderBook` | `tests/unit/test_lob_and_risk.py` | Zero crossed books or overfills | PASS |
| MS-02 | Risk limits w/ outstanding orders & kill switch | `src/engine/risk_manager.py` | `RiskManager` | `tests/unit/test_lob_and_risk.py` | Blocks excess exposure & risk-increasing orders | PASS |
| MS-03 | Fixed, Adaptive, Avellaneda-Stoikov comparison | `src/engine/strategies.py` | `MarketMakerStrategy` | `reports/metrics.json` | Adaptive `+$803.27`, AS DD `-0.063%` vs Fixed `+$62.99` | PASS |
| MS-04 | Adversarial simulation & multi-seed OOS | `src/engine/adversarial_sim.py` | `generate_adversarial_event_stream` | `reports/metrics.json` | 5 OOS seeds positive net P&L, `0` inv violations | PASS |
| MS-05 | All 10 LOB/accounting/replay invariants | `src/invariants/verifier.py` | `verify_all_strategy_invariants` | `tests/integration/test_sim_and_invariants.py` | `0` violations across 20k+ ticks | PASS |
| MS-06 | Official Yubi tournament adapter | `src/services/tournament_adapter.py` | `OfficialYubiTournamentAdapterStub` | `tests/integration/test_sim_and_invariants.py` | Marked `AWAITING_OFFICIAL_INTEGRATION` (`NotImplementedError` if called) | NOT APPLICABLE |
| MS-07 | Interactive Dashboard (Playwright) & Docker | `src/dashboard/app.py`, `Dockerfile` | Streamlit UI & Container | `validation-evidence/docker/project-03-marketshield_docker.log`, `ui_validation_report.json` | Live UI PASS (4 tabs, 4 charts, 0 errors); Local Docker + GitHub CI PASS (`appuser`, `run=0`, `pytest=0`, `/health=200`) | PASS |
