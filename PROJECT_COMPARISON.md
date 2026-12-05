# Project Comparison & Official Submission Recommendation

> **Score Disclaimer:** All numerical scores below are **internal engineering estimates** computed transparently from verified local artifacts, **not** official Yubi evaluation scores.

## Official Evaluation Rubric Weights

- **Correctness & System Invariants:** `35%`
- **Software Engineering Rigor & Maintainability:** `25%`
- **Performance Optimization & Quantitative Depth:** `20%`
- **Technical Defense & Architectural Mastery:** `20%`

## Side-by-Side Comparison

| Dimension | P4: VoiceGuard AI | P1: BondPrecision | P5: PortfolioGuard AI | P2: ValuSense AI | P3: MarketShield |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Mandatory Req Status** | Core PASS + Live UI PASS + Local & CI Docker PASS | Core PASS + Live UI PASS + Local & CI Docker PASS | Core PASS + Live UI PASS + Local & CI Docker PASS | Core PASS + Live UI PASS + Local & CI Docker PASS | Core PASS + Live UI PASS + Local & CI Docker PASS (`NOT APPLICABLE` spec) |
| **Automated Tests (`74` total)** | `27/27` passed (7 categories) | `16/16` passed (6 categories) | `10/10` passed (5 categories) | `10/10` passed (4 categories) | `11/11` passed (4 categories) |
| **Coverage (Backend / Total)** | `92.04%` / `81.78%` | `95.51%` / `86.64%` | `93.95%` / `85.65%` | `94.07%` / `80.13%` | `95.20%` / `86.23%` |
| **Security (`pip-audit` + `bandit`)** | `0` CVEs, `0` High/Med | `0` CVEs, `0` High/Med | `0` CVEs, `0` High/Med | `0` CVEs, `0` High/Med | `0` CVEs, `0` High/Med |
| **Live Streamlit UI (Playwright)** | PASS (`5` tabs, `4` charts) | PASS (`4` tabs, `4` charts) | PASS (`4` tabs, `3` charts) | PASS (`3` tabs, `3` charts) | PASS (`4` tabs, `4` charts) |
| **Invariant Violations** | `0` | `0` | `0` | `0` | `0` |
| **Mathematical / ML Rigor** | Strict F1 `0.987146`, Crit Recall `1.000`, Fixtures `1.000` | Max Ref Err `4.956e-9`, YTM `1e-12`, Accr `0.0` | `0` unsuitable trades, `285` (`2,895` 10x) blocked, `0.0` recon err, HHI/corr | ML MAE `2.0113 < 2.2486` Ridge; In-dist 95% cov `94.98%` | Adaptive `+$803.27`, AS DD `-0.063%` vs Fixed `+$62.99` |
| **Performance & 10x Scale** | `4.71x`/`3.41x` DB speedup; `1M` calls `246.73s` (`76.33 MB`) | `41.00x` speedup on `100k` (`1.99s`); `1M` `232.57s` | `34.7x` churn fix; `500` accts `7.73s` (`32.6k/s`) | `3.5k` bonds `18.34s` (`31.26 MB`) | `20k` ticks `42.54s` (`28k` fills) |
| **Technical Complexity** | High (Hybrid AI + WAL + MP) | High (Financial Math + Vector) | High (Multi-agent + HMAC) | High (Conformal + OOD) | High (Event LOB + AS) |
| **Defense Difficulty** | Moderate–High (clear guarantees) | High (day-count edge cases) | Moderate–High (clear invariants) | High (conformal exchangeability) | High (microstructure) |

## Internal Weighted Score Estimate (Out of 100)

| Project | Correctness (35%) | Rigor & Tests (25%) | Perf & Quant (20%) | Defense & Arch (20%) | **Estimated Total** |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. VoiceGuard AI (`project-04-voiceguard`)** | `34.0 / 35` | `24.5 / 25` | `19.0 / 20` | `19.0 / 20` | **`96.5 / 100`** |
| **2. BondPrecision (`project-01-bond-precision`)** | `34.0 / 35` | `24.0 / 25` | `19.5 / 20` | `18.5 / 20` | **`96.0 / 100`** |
| **3. PortfolioGuard AI (`project-05-portfolioguard`)** | `33.5 / 35` | `23.5 / 25` | `18.5 / 20` | `18.5 / 20` | **`94.0 / 100`** |
| **4. ValuSense AI (`project-02-valusense`)** | `33.0 / 35` | `23.0 / 25` | `18.0 / 20` | `18.5 / 20` | **`92.5 / 100`** |
| **5. MarketShield (`project-03-marketshield`)** | `32.5 / 35` | `23.0 / 25` | `18.0 / 20` | `18.0 / 20` | **`91.5 / 100`** |

## Final Submission Recommendation

**Recommended Project for Official Submission: `project-04-voiceguard` (VoiceGuard AI)** (Runner-up: `project-01-bond-precision`).

### Rationale
1. **Deepest Verification Breadth:** `27` passing tests across unit, integration, invariants, Hypothesis property-based, adversarial, 8-thread concurrency, and regression suites (`92.04%` backend coverage)—plus SQLite WAL crash recovery, CSV formula escaping, and idempotency proofs.
2. **True 10x Scale Execution:** Actually executed **100,000 calls (`33.23s`, `3,009.53/s`)** and **1,000,000 calls (`246.73s`, `4,052.97/s`, flat `76.33 MB` RAM)** with `0` invariant violations.
3. **Strongest Yubi Alignment & Defense Clarity:** Directly addresses regulated financial voice-agent safety with deterministic fail-closed invariants, prompt-injection defense, and zero unredacted PII leakage.

## Pre-Submission Checklist & Exact Extraction Commands

Before submitting an individual extracted folder externally:
1. All 5 projects passed `docker build`, non-root `appuser`, `python -m src.main run`, `pytest`, and `/health` API checks locally (`validation-evidence/docker/docker_validation_report.json`) and on GitHub Actions CI (`ubuntu-latest`, run [`47530131976`](https://github.com/PranathiKaparthi/yubi-assesment/actions/runs/47530131976)).
2. Extract the selected project folder into a clean standalone Git repository (or use the pre-built `submission-packages/*-standalone.zip` bundles).
