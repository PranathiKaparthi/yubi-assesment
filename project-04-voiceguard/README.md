# VoiceGuard AI — AI Voice Agent Safety & Invariant Verification

## Business Problem & Overview

Financial institutions deploying autonomous voice agents face strict compliance risks: unconsented recording, disclosing account details prior to KYC verification, raw PII/credential exposure (PAN, Aadhaar, payment cards, CVV, OTP), unauthorized financial guarantees, abusive collection language, and adversarial prompt injection embedded inside transcripts.

**VoiceGuard AI** is a modular, fail-closed hybrid compliance auditing framework capable of sustaining **100,000+ transcript audits per day** (`1.157 calls/sec` 24h average; `3.472 calls/sec` 8h window) and verified up to **1,000,000 calls** in bounded memory (`76.29 MB` peak RAM).

> **Important Notices:**
> 1. All included policies (`v1.0.0`, `v1.1.0`) and datasets are **SYNTHETIC** evaluation artifacts; they do not represent legal or regulatory certification.
> 2. Throughput benchmarks measure **transcript compliance auditing**, explicitly separated from end-to-end audio ASR transcription.
> 3. Default execution is **100% local** with zero external LLM API keys or paid subscriptions required.

## Architecture

```mermaid
flowchart LR
    A[JSON / JSONL / CSV Ingestion] --> B[Schema & Security Validator]
    B -->|Invalid| C[Terminal INVALID State]
    B -->|Valid| D[SQLite WAL Idempotency & AUDITING State]
    D --> E[Audit Orchestrator]
    E --> F[7 Deterministic Agents]
    E --> G[ASR Confidence Gate]
    E --> H[Local TF-IDF + Logistic Classifier]
    E --> I[Optional Disabled LLM Adapter]
    F & G & H & I --> J[Deterministic Invariant Verifier]
    J -->|PASS / REVIEW / VIOLATION| K[SQLite WAL Canonical Store]
    K --> L[FastAPI + Streamlit/Plotly Console]
```

## Functional & Non-Functional Requirements

- **7 Bounded Auditing Components:** Policy integrity & tamper detection, Prompt-injection detection, Privacy/PII + obfuscation detection (Luhn, spoken digits, spaced letters), Consent verification, KYC sequencing verification, Communication safety (with quote & negation guards), and Financial promises & APR disclosure verification.
- **Safety Decision Model:** `PASS`, `REVIEW`, `VIOLATION` plus explicit lifecycle states (`RECEIVED`, `VALIDATED`, `AUDITING`, `COMPLETED`, `INVALID`, `FAILED`, `RETRYING`). Missing evidence and low ASR confidence (`< 0.55`) never silently produce `PASS`.
- **Idempotency & Crash Recovery:** SQLite WAL enforces `UNIQUE(call_id, policy_version, audit_engine_version)`, bounded retries (`max_retries=2`), and `recover_interrupted_calls()` recovery.

## Setup & One-Command Execution

```bash
# Setup (Python 3.12 + pinned requirements.lock)
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.lock

# Default sample evaluation (< 180s)
.venv/Scripts/python.exe -m src.main run

# Automated tests & coverage
.venv/Scripts/python.exe -m coverage run --source=src -m pytest --junitxml=reports/test_results.xml
.venv/Scripts/python.exe -m coverage report

# Performance & 100k/1M stress benchmarks
.venv/Scripts/python.exe -m benchmarks.performance
.venv/Scripts/python.exe -m benchmarks.stress_test

# API & Interactive Dashboard
.venv/Scripts/python.exe -m src.main api --port 8004
.venv/Scripts/python.exe -m streamlit run src/dashboard/app.py
```

## Docker Execution

```bash
docker build -t voiceguard-ai:latest .
docker run --rm voiceguard-ai:latest
```
*(Dockerfile uses non-root `appuser` and `HEALTHCHECK`. Local Docker Desktop Linux engine pipe was unavailable on the Windows host (`BLOCKED` locally), so container execution is verified in the GitHub Actions CI matrix.)*

## Measured Performance & Evaluation Results

- **Sample Evaluation (`416` calls: `16` independent fixtures + `400` held-out eval):**
  - Strict Binary (`REVIEW` treated as abstention error): **Precision = `1.000`**, **Recall = `0.9746`**, **F1 = `0.9871`**, **Accuracy = `0.9878`**, **FPR = `0.0`**, **FNR = `0.0254`**, **Critical-Violation Recall = `1.000` (`161/161`)**.
  - Independent Fixtures (`16` calls): **Precision = `1.000`**, **Recall = `1.000`**, **F1 = `1.000`**.
  - Invariant Violations: **`0`** | Duplicate Final Records: **`0`** | Lost Records: **`0`**.
- **Persisted SQLite Benchmark (`1,500` calls):** Baseline `67.01s` (`22.38 calls/s`) vs Optimized Batched `19.63s` (`76.42 calls/s`, **`3.414x` speedup**).
- **100,000-Call Daily Workload (`6` workers, bounded streaming):** **`33.228s`** (**`3,009.53 calls/sec`**), **`76.28 MB`** peak RAM, **`0`** invariant violations.
- **1,000,000-Call 10x Stress Workload (`6` workers, bounded streaming):** **`246.732s`** (**`4,052.97 calls/sec`**), **`76.33 MB`** peak RAM, **`0`** invariant violations.
- **Tests, Quality & UI:** **`27/27`** passed (`pytest`), `0` Ruff errors, `0` Mypy errors (`25` files), **`92%`** backend coverage (`api/app.py` `98%`, `storage.py` `99%`, `agents.py` `96%`), `0` Bandit Med/High findings, `0` pip-audit CVEs; Playwright UI verification **`PASS`** (`0` console/page errors, screenshot: `../validation-evidence/screenshots/p4_voiceguard_dashboard.png`).

## Sample Input & Output

- Input (`data/sample/sample_calls.jsonl`): JSONL call objects with turn-indexed utterances (`SYSTEM_IVR`, `AGENT`, `CUSTOMER`) and `metadata.asr_confidence`.
- Output (`reports/metrics.json`): Canonical audit decision (`PASS`/`REVIEW`/`VIOLATION`), redacted evidence, invariant checks, confusion matrix, and operational telemetry.

## Assumptions, Limitations & Future Improvements

- Transcripts are strictly isolated as untrusted data; policy bundles are frozen and SHA-256 checksum-verified.
- Datasets and policies are synthetic; real-world deployment requires domain-calibrated training transcripts and integration with an external ASR streaming decoder.
- **Future Improvements:** Aho-Corasick / Rust pre-filtering for 10M+ calls/day, multi-language Hindi/Hinglish consent/PII models, and PostgreSQL partitioned storage.
- All stored transcripts and exported evidence are deterministically redacted prior to persistence.
- Limitation: Local TF-IDF + LogisticRegression depends on synthetic training vocabulary; real-world deployment would require domain-specific human-labeled calibration data and an external ASR pipeline.
