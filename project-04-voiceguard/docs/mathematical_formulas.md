# VoiceGuard AI — Mathematical & Evaluation Formulas

## 1. Classification Metrics (`src/metrics/collector.py`)

For binary safety evaluation (`VIOLATION` = Positive, `PASS` = Negative):

- **Precision:** $\text{Precision} = \frac{TP}{TP + FP}$ (reported as `None`/`N/A` if $TP + FP = 0$)
- **Recall:** $\text{Recall} = \frac{TP}{TP + FN}$ (reported as `None`/`N/A` if $TP + FN = 0$)
- **F1 Score:** $F_1 = \frac{2 \times \text{Precision} \times \text{Recall}}{\text{Precision} + \text{Recall}}$
- **Accuracy:** $\text{Accuracy} = \frac{TP + TN}{TP + FP + TN + FN}$
- **False Positive Rate:** $\text{FPR} = \frac{FP}{FP + TN}$
- **False Negative Rate:** $\text{FNR} = \frac{FN}{FN + TP}$

### Treatment of `REVIEW` Abstentions

- `REVIEW` decisions are **never** counted as correct `PASS` decisions.
- Both views are reported explicitly:
  1. **Strict (`binary_strict_with_abstentions`)**: `REVIEW` on a ground-truth `VIOLATION` counts as `FN`; `REVIEW` on a ground-truth `PASS` counts as `FP`.
  2. **Decided (`binary_decided_without_abstentions`)**: Evaluates only non-abstained `PASS`/`VIOLATION` calls while reporting `abstention_review_count` separately.
- Multi-class (`PASS`, `REVIEW`, `VIOLATION`) **Macro P/R/F1**, **Micro P/R/F1**, **Weighted F1**, and **Per-Policy Precision & Recall** are computed alongside **Critical-Violation Recall**.

## 2. Luhn Payment Card Checksum (`src/engine/redaction.py`)

For a candidate digit sequence $d_0 d_1 \dots d_{n-1}$ with $13 \le n \le 19$, indexing from right to left ($k = 0 \dots n-1$):

$$S = \sum_{k=0}^{n-1} f(d_{n-1-k}, k), \quad f(d, k) = \begin{cases} d & k \text{ even} \\ 2d - 9 & k \text{ odd and } 2d > 9 \\ 2d & k \text{ odd and } 2d \le 9 \end{cases}$$

A sequence passes Luhn validation iff $S \equiv 0 \pmod{10}$.

## 3. Operational & Performance Metrics

- **Transcript Throughput:** $\text{Throughput} = \frac{\text{Processed Calls}}{\text{Elapsed Seconds}}$ (transcript auditing only; excludes audio ASR)
- **Audit Completeness:** $\frac{\text{Completed} + \text{Invalid} + \text{Failed}}{\text{Total Attempted}} \times 100\%$
- **Speedup:** $\frac{T_{\text{baseline}}}{T_{\text{optimized}}}$
- **Runtime Reduction:** $\frac{T_{\text{baseline}} - T_{\text{optimized}}}{T_{\text{baseline}}} \times 100\%$
- **Estimated Daily Capacity:** $\lfloor \text{Successful Throughput} \times 86400 \rfloor$ (24h) or $\times 28800$ (8h), explicitly labeled as transcript-auditing estimates.
