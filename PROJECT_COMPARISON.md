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
| **Mandatory Req Status** | Core PASS (Docker/UI open) | Core PASS (Docker/UI open) | Core PASS (Docker/UI open) | Core PASS (Docker/UI open) | Core PASS (Tournament `AWAITING_SPEC`, Docker/UI open) |
| **Automated Tests** | `24/24` passed (7 categories) | `12/12` passed (6 categories) | `6/6` passed (5 categories) | `6/6` passed (4 categories) | `4/4` passed (4 categories) |
| **Invariant Violations** | `0` | `0` | `0` | `0` | `0` |
| **Mathematical / ML Rigor** | Strict F1 `0.9871`, Crit Recall `1.000`, Fixtures `1.000` | Max Ref Err `4.96e-9`, YTM `1e-12`, Accr `0.0` | `0` unsuitable trades, `285` (`2,895` 10x) blocked, `0.0` recon err | ML MAE `2.011 < 2.249` Ridge; In-dist 95% cov `94.98%` | Adaptive `+$803.27`, AS DD `-0.063%` vs Fixed `+$62.99` |
| **Performance & 10x Scale** | `3.68x` DB speedup; `1M` calls in `479.8s` (`76.3 MB`) | `33.41x` speedup on `100k` (`2.99s`); `1M` in `279.4s` | `34.7x` churn fix; `500` accts in `7.12s` (`35.4k/s`) | `3.5k` bonds in `25.0s` (`31.3 MB`) | `20k` ticks in `57.4s` (`28k` fills) |
| **Technical Complexity** | High (Hybrid AI + WAL + MP) | High (Financial Math + Vector) | High (Multi-agent + HMAC) | High (Conformal + OOD) | High (Event LOB + AS) |
| **Defense Difficulty** | Moderate–High (clear guarantees) | High (day-count edge cases) | Moderate–High (clear invariants) | High (conformal exchangeability) | High (microstructure) |

## Internal Weighted Score Estimate (Out of 100)

| Project | Correctness (35%) | Rigor & Tests (25%) | Perf & Quant (20%) | Defense & Arch (20%) | **Estimated Total** |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. VoiceGuard AI (`project-04-voiceguard`)** | `33.5 / 35` | `24.0 / 25` | `18.5 / 20` | `19.0 / 20` | **`95.0 / 100`** |
| **2. BondPrecision (`project-01-bond-precision`)** | `33.5 / 35` | `22.5 / 25` | `19.5 / 20` | `18.5 / 20` | **`94.0 / 100`** |
| **3. PortfolioGuard AI (`project-05-portfolioguard`)** | `33.0 / 35` | `22.5 / 25` | `18.5 / 20` | `18.5 / 20` | **`92.5 / 100`** |
| **4. ValuSense AI (`project-02-valusense`)** | `32.5 / 35` | `22.0 / 25` | `18.0 / 20` | `18.5 / 20` | **`91.0 / 100`** |
| **5. MarketShield (`project-03-marketshield`)** | `32.0 / 35` | `21.5 / 25` | `18.0 / 20` | `18.0 / 20` | **`89.5 / 100`** |

## Final Submission Recommendation

**Recommended Project for Official Submission: `project-04-voiceguard` (VoiceGuard AI)** (Runner-up: `project-01-bond-precision`).

### Rationale
1. **Deepest Verification Breadth:** `24` passing tests across unit, integration, invariants, Hypothesis property-based, adversarial, 8-thread concurrency, and regression suites—plus SQLite WAL crash recovery and idempotency proofs.
2. **True 10x Scale Execution:** Actually executed **100,000 calls (`63.93s`)** and **1,000,000 calls (`479.76s`, flat `76.29 MB` RAM)** with `0` invariant violations.
3. **Strongest Yubi Alignment & Defense Clarity:** Directly addresses production AI voice-agent safety with deterministic fail-closed invariants, prompt-injection defense, and zero unredacted PII leakage.

## Pre-Submission Checklist & Exact Git Commands

Before submitting externally:
1. Start Docker Desktop and verify `docker build` + `docker run --rm` on the selected project.
2. Fill Candidate Full Name, VIT Roll Number, and GitHub Repository URL inside `SUBMISSION.md`.
3. Extract the selected project folder into a clean standalone Git repository (without `.venv/`, `__pycache__/`, `.db` files) and run:

```bash
cd project-04-voiceguard
git init
git add .
git status   # verify no .venv, *.db, or secrets are staged
git commit -m "feat: VoiceGuard AI complete verified submission"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
git rev-parse HEAD   # record exact frozen commit SHA for official portal submission
```
