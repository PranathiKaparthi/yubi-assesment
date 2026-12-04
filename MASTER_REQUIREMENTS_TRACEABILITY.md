# Master Requirements Traceability Matrix

| Project | Req Scope | Detailed Traceability File | Automated Tests | Invariant Violations | Key Verified Metrics | Overall Core Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P1: BondPrecision** | Fixed-income pricing, 7 day-counts, stubs, YTM, curves, Greeks, 100k batch | [REQUIREMENTS_TRACEABILITY.md](project-01-bond-precision/docs/REQUIREMENTS_TRACEABILITY.md) | `12/12` passed | `0` (`1,020` checks) | Max ref err `4.96e-9`; 100k speedup `33.41x` (`2.99s`) | PASS (Docker `NOT VERIFIED`) |
| **P2: ValuSense AI** | Illiquid valuation, conformal 80/90/95% PIs, OOD/stale detection, leakage guard | [REQUIREMENTS_TRACEABILITY.md](project-02-valusense/docs/REQUIREMENTS_TRACEABILITY.md) | `6/6` passed | `0` (`350` preds) | ML MAE `2.0113` < Ridge `2.2486`; In-dist 95% cov `94.98%` | PASS (Docker `NOT VERIFIED`) |
| **P3: MarketShield** | LOB simulator, risk/kill switch, Fixed vs Adaptive vs Avellaneda-Stoikov | [REQUIREMENTS_TRACEABILITY.md](project-03-marketshield/docs/REQUIREMENTS_TRACEABILITY.md) | `4/4` passed | `0` (`20k` ticks) | Adaptive `+$803.27`, AS DD `-0.063%` vs Fixed `+$62.99` | PASS (Tournament `AWAITING_SPEC`, Docker `NOT VERIFIED`) |
| **P4: VoiceGuard AI** | Hybrid voice safety, 7 agents, SQLite WAL idempotency, 100k/1M scale | [REQUIREMENTS_TRACEABILITY.md](project-04-voiceguard/docs/REQUIREMENTS_TRACEABILITY.md) | `24/24` passed | `0` (`1.1M+` calls) | Strict F1 `0.9871`, Crit Recall `1.000`; 1M in `479.76s` (`76.29 MB`) | PASS (Docker `NOT VERIFIED`) |
| **P5: PortfolioGuard AI** | 50 accounts × 504 days, compliance gateway, atomic ledger, 500-acct stress | [REQUIREMENTS_TRACEABILITY.md](project-05-portfolioguard/docs/REQUIREMENTS_TRACEABILITY.md) | `6/6` passed | `0` (`252k` acct-days) | `0` unsuitable trades, `285` (`2,895` at 10x) blocked; `5.88s` / `7.12s` | PASS (Docker `NOT VERIFIED`) |

> **Assignment Source Caveat:** `VIT X Yubi Assignment (1).pdf` was not present on disk (`assignment/README.md`), so requirements reflect the complete prompt brief.
