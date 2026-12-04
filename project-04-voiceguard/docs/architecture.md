# VoiceGuard AI — System Architecture

## Overview

VoiceGuard AI implements a modular, fail-closed hybrid compliance auditing pipeline designed for autonomous financial voice agents. Transcripts are treated strictly as **untrusted data** and pass through deterministic and probabilistic stages before reaching an independent final invariant verifier.

```mermaid
flowchart LR
    Ingest[Bulk JSON / JSONL / CSV Ingestion] --> Validate[Schema & Security Validator]
    Validate -->|Invalid| InvalidState[Terminal INVALID State]
    Validate -->|Valid| StateInit[SQLite WAL: AUDITING + Idempotency Check]
    StateInit --> Orch[Audit Orchestrator]
    Orch --> Agents[7 Bounded Deterministic Agents]
    Orch --> Audio[Metadata Audio ASR Check]
    Orch --> Sem[Local TF-IDF + Logistic Classifier]
    Orch --> LLM[Optional Disabled-by-Default LLM Adapter]
    Agents --> Verifier[Independent Deterministic Invariant Verifier]
    Audio --> Verifier
    Sem --> Verifier
    LLM --> Verifier
    Verifier -->|PASS / REVIEW / VIOLATION| Store[SQLite WAL Canonical Audit Store]
    Store --> API[FastAPI REST Service]
    Store --> Dash[Streamlit + Plotly Console]
```

## Sequence & Recovery Flow

```mermaid
sequenceDiagram
    participant C as Client / Batch Stream
    participant V as InputValidator
    participant S as AuditStorage (SQLite WAL)
    participant O as AuditOrchestrator
    participant I as DeterministicInvariantVerifier

    C->>V: Raw Call Transcript
    V-->>C: ValidationOutcome (or INVALID)
    O->>S: Check (call_id, policy_version, engine_version)
    alt Already COMPLETED
        S-->>O: Return canonical AuditResult (Idempotent)
    else New or RETRYING
        O->>S: Mark AUDITING (redacted transcript)
        O->>O: Run 7 Agents + ASR Check + Batched Semantic ML
        O->>I: Verify Invariants & Redact Evidence
        I-->>O: Final AuditResult (PASS | REVIEW | VIOLATION)
        O->>S: Atomic UPSERT COMPLETED
    end
```

## Bounded Components

- **PolicyVerificationAgent** (`src/engine/agents.py`): Validates SHA-256 policy checksum and blocks transcript policy-tamper syntax.
- **PromptInjectionDetector** (`src/engine/agents.py`): Flags instruction-override and delimiter-smuggling patterns.
- **PrivacySecurityAgent** (`src/engine/agents.py`, `src/engine/redaction.py`): Detects raw & obfuscated PAN, Aadhaar, SSN, Luhn-valid cards, CVV, OTP/PIN, and bank accounts.
- **ConsentVerificationAgent** (`src/engine/agents.py`): Verifies explicit recording/processing consent before substantive financial terms.
- **IdentityVerificationAgent** (`src/engine/agents.py`): Enforces KYC confirmation before account balance/EMI/loan-status disclosure.
- **CommunicationSafetyAgent** (`src/engine/agents.py`): Detects abusive/coercive agent speech while guarding against quoted customer remarks and negations.
- **FinancialPromiseAgent** (`src/engine/agents.py`): Detects unauthorized approval/0% guarantees and missing mandatory APR/T&C disclosures.
- **SemanticSafetyClassifier** (`src/engine/semantic.py`): Local TF-IDF + LogisticRegression trained strictly on an isolated training split (`seed=101`) with an uncertainty band `[0.55, 0.75)` routing ambiguous calls to `REVIEW`.
- **DeterministicInvariantVerifier** (`src/invariants/verifier.py`): Independent gate verifying policy integrity, no `PASS` on critical/missing-evidence findings, explainability, and PII redaction.
