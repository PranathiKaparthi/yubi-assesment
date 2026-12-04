# VoiceGuard AI — Mandatory AI Assistance Audit Log

This log documents **genuine** defects and incorrect assumptions discovered in AI-assisted implementations during VoiceGuard AI development and testing.

## Incident 1 — Regex Ordering Caused 16-Digit Payment Cards to Partially Match Aadhaar Redaction

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Implementing multi-pattern PII redaction in `src/engine/redaction.py`.
- **Generated Implementation:** `redact_text()` applied `AADHAAR_RE` (`\b[2-9][0-9]{3}[\s\-]?[0-9]{4}[\s\-]?[0-9]{4}\b`) *before* `CARD_CANDIDATE_RE` (`luhn_check`).
- **Incorrect Assumption / Defect Identified:** Assumed `\b` at the end of a 12-digit block wouldn't match inside a space-separated 16-digit Visa card (`"4111 1111 1111 1111"`). Because spaces are word boundaries, `AADHAAR_RE` consumed the first 12 digits (`"4111 1111 1111"`), replacing it with `"[REDACTED_AADHAAR] 1111"`, leaving 4 digits exposed and never hitting `[REDACTED_CARD]`.
- **How Discovered:** Failed `tests/unit/test_agents_and_redaction.py::test_luhn_and_redaction` with `AssertionError: assert '[REDACTED_CARD]' in '..., Card [REDACTED_AADHAAR] 1111'`.
- **Root Cause:** Missing negative lookahead on `AADHAAR_RE` (`(?![\s\-]?\d)`) and incorrect ordering relative to 13–19 digit Luhn card matching.
- **Corrected Implementation:** Tightened `AADHAAR_RE` with `(?![\s\-]?\d)` and executed Luhn-validated `CARD_CANDIDATE_RE` replacement *prior* to `AADHAAR_RE`.
- **Regression Test:** `tests/regression/test_regressions.py::test_regression_card_redacted_before_aadhaar`.
- **Actual Verification Result:** Passed in `pytest` (`24 passed`).
- **Remaining Limitation:** Unstructured 12-digit numbers not starting with `0` or `1` without context can still match `AADHAAR_RE` and be conservatively redacted.

## Incident 2 — Semantic Classifier Label Misattribution & Quoted-Text Escalation

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Wiring `SemanticSafetyClassifier` (`src/engine/semantic.py`) into `AuditOrchestrator` and `src/main.py`.
- **Generated Implementation:** Trained TF-IDF + LogisticRegression on *all* `VIOLATION` calls (including `MISSING_CONSENT` and `PROMPT_INJECTION`) and emitted `ViolationCategory.UNAUTHORIZED_PROMISE` whenever `predict_proba >= review_high`, without stripping quoted customer remarks in `_extract_agent_text`.
- **Incorrect Assumption / Defect Identified:**
  1. Attributing every high semantic risk score to `UNAUTHORIZED_PROMISE` generated **150 false positives** for `UNAUTHORIZED_PROMISE` in `reports/metrics.json` (`precision = 0.171`) because it fired alongside deterministic `PII`/`MISSING_CONSENT` findings.
  2. Unstripped quoted text (`"I see the customer reported 'you are an idiot'"`) pushed safe fixture `FIX-SAFE-QUOTED-003` into the `REVIEW` uncertainty band (`p = 0.715`).
- **How Discovered:** Direct inspection of `reports/metrics.json` per-policy metrics and failure of `tests/invariants/test_invariants.py::test_independent_fixtures_invariants`.
- **Root Cause:** Training-target mismatch (non-agent-text violations labeled positive), missing quote sanitization in TF-IDF feature extraction, and unguarded semantic finding emission even when deterministic agents already produced findings.
- **Corrected Implementation:**
  1. Applied `_strip_quoted_segments()` inside `SemanticSafetyClassifier._extract_agent_text()`.
  2. Scoped semantic training positives to agent-language violation scenarios (`unauthorized_promise`, `paraphrased_risk`, `abusive`) and added diverse safe support/grievance examples in `data/generator.py`.
  3. Restricted `AuditOrchestrator` to attach semantic findings only when deterministic agents found no deterministic violation, and allowed high-confidence semantic findings (`Severity.HIGH`) to classify as `VIOLATION`.
- **Regression Test:** `tests/regression/test_regressions.py::test_regression_quoted_abuse_does_not_trigger_semantic_review`.
- **Actual Verification Result:** `24 passed` in `pytest`; `strict_f1` improved from `0.9721` to `0.9871`, and `FIX-SAFE-QUOTED-003` passes cleanly.
- **Remaining Limitation:** Semantic classifier relies on synthetic training vocabulary; novel real-world slang or domain jargon outside the training distribution falls back to deterministic rules or human `REVIEW`.
