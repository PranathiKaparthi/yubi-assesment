# VoiceGuard AI — Mathematical & Statistical Validation Report

## 1. Metric Formulas Independently Verified

All classification and operational formulas in `src/metrics/collector.py` were validated with dedicated unit tests (`tests/unit/test_metrics_and_main.py`):

- **Undefined Denominator Handling:** Verified `TP+FP == 0` and `TP+FN == 0` return `None` (`N/A`), never `0.0` or `1.0`.
- **Abstention Rigor:** Verified `REVIEW` on a ground-truth `VIOLATION` counts as `FN` in strict binary evaluation (`binary_strict_with_abstentions`) and is never counted as a correct `PASS`.
- **Luhn Checksum:** Verified against Visa test card `4111111111111111` (valid) and `4111111111111112` (invalid), plus short strings `12345` (invalid).

## 2. Empirical Results (`reports/metrics.json`)

- **Evaluation Set (`416` calls):**
  - Confusion Matrix (`True -> Pred`): `PASS->PASS: 212`, `REVIEW->REVIEW: 7`, `VIOLATION->VIOLATION: 192`, `VIOLATION->REVIEW: 2`, `VIOLATION->PASS: 3` (all 3 were non-critical paraphrased phrasing outside training vocabulary).
  - Strict Binary: Precision `1.000`, Recall `0.974619`, F1 `0.987146`, Accuracy `0.987775`.
  - Non-Abstention Binary: Precision `1.000`, Recall `0.984615`, F1 `0.992248`.
  - Critical-Violation Recall: **`1.000` (`161/161`)**.
- **Independent Hand-Authored Fixtures (`16` calls):**
  - Precision `1.000`, Recall `1.000`, F1 `1.000`, Macro F1 `1.000`.
