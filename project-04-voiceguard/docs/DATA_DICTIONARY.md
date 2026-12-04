# VoiceGuard AI — Data Dictionary

> **Data Source Notice:** All included datasets (`data/sample/sample_calls.jsonl`, `data/evaluation/independent_fixtures.json`, and generated splits in `data/generator.py`) are **SYNTHETIC** financial servicing transcripts created for reproducible evaluation.

## Input Schema (`CallRecord`)

| Field | Type | Unit / Format | Allowed Range / Values | Source / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `call_id` | `string` | Identifier | 1–128 chars; no `/`, `\`, `..`, `\0` | Input JSON/CSV |
| `utterances` | `list[Utterance]` | Array | 1 to 2,000 turns; <= 500,000 chars total | Input JSON/CSV |
| `utterances[].turn_index` | `integer` | Zero-based turn | `>= 0` | Input JSON/CSV |
| `utterances[].speaker` | `enum` | Role | `AGENT`, `CUSTOMER`, `SYSTEM_IVR` | Input JSON/CSV |
| `utterances[].timestamp_sec` | `float` | Seconds | Finite `>= 0.0`, monotonically non-decreasing | Input JSON/CSV |
| `utterances[].text` | `string` | UTF-8 text | 1–20,000 chars, non-whitespace | Untrusted transcript data |
| `metadata.channel` | `string` | Channel label | Default `"voice"` | Optional metadata |
| `metadata.language` | `string` | ISO-639 code | Default `"en"` | Optional metadata |
| `metadata.call_type` | `string` | Domain category | e.g. `"loan_servicing"`, `"collections"` | Optional metadata |
| `metadata.asr_confidence` | `float \| null` | Probability | `[0.0, 1.0]` finite or `null` | `< 0.55` escalates to `REVIEW` |

## Output Schema (`AuditResult`)

| Field | Type | Allowed Values / Format | Notes |
| :--- | :--- | :--- | :--- |
| `call_id` | `string` | Call identifier | Canonical key with `policy_version`, `audit_engine_version` |
| `policy_version` | `string` | `v1.0.0`, `v1.1.0` | Versioned immutable synthetic policy bundle |
| `policy_checksum` | `string` | 64-char SHA-256 hex | Proves policy integrity |
| `audit_timestamp` | `datetime` | UTC ISO-8601 | Execution timestamp |
| `decision` | `enum \| null` | `PASS`, `REVIEW`, `VIOLATION`, `null` | `null` only when `processing_status == INVALID` |
| `processing_status` | `enum` | `RECEIVED`, `VALIDATED`, `AUDITING`, `COMPLETED`, `INVALID`, `FAILED`, `RETRYING` | Explicit lifecycle state |
| `violation_categories` | `list[enum]` | 9 `ViolationCategory` values | Empty for `PASS` |
| `severity` | `enum \| null` | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` | Max finding severity |
| `evidence_locations` | `list[string]` | e.g. `"turn:2@7.0s"` | Exact turn & timestamp |
| `redacted_evidence` | `list[string]` | Redacted snippets | Zero unredacted PAN/Aadhaar/Card/OTP/CVV |
| `explanation` | `string` | Human-readable rationale | Non-empty on every decision |
| `confidence` | `float \| null` | `[0.0, 1.0]` | Max finding confidence or `0.95` on `PASS` |
| `audit_engine_version` | `string` | `"1.0.0"` | Engine provenance |
