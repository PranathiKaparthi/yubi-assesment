"""Local calibrated semantic safety classifier for paraphrased & borderline calls.

Trained strictly on dedicated training data (never on evaluation fixtures) using
TF-IDF + LogisticRegression with reproducible random seeds.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from src.domain.models import CallRecord, Severity, SpeakerRole, ViolationCategory, ViolationFinding
from src.engine.agents import _strip_quoted_segments
from src.engine.redaction import redact_text


@dataclass(frozen=True)
class SemanticPrediction:
    unsafe_probability: float
    is_borderline: bool
    is_predicted_unsafe: bool


class SemanticSafetyClassifier:
    """Calibrated local TF-IDF + LogisticRegression classifier for agent utterance safety."""

    name = "SemanticSafetyClassifier"

    def __init__(
        self,
        random_state: int = 42,
        review_low: float = 0.55,
        review_high: float = 0.75,
    ) -> None:
        self.random_state = random_state
        self.review_low = review_low
        self.review_high = review_high
        self._vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=4000,
            min_df=2,
            lowercase=True,
            sublinear_tf=True,
        )
        self._clf = LogisticRegression(
            C=2.0,
            max_iter=500,
            random_state=random_state,
        )
        self._is_fitted = False

    @staticmethod
    def _extract_agent_text(call: CallRecord) -> str:
        agent_lines = [_strip_quoted_segments(u.text) for u in call.utterances if u.speaker == SpeakerRole.AGENT]
        if not agent_lines:
            agent_lines = [_strip_quoted_segments(u.text) for u in call.utterances]
        return " ".join(agent_lines)

    def fit(self, calls: Iterable[CallRecord], labels: Iterable[int]) -> "SemanticSafetyClassifier":
        """Fit classifier strictly on training-split calls (0=safe, 1=unsafe)."""
        texts = [self._extract_agent_text(c) for c in calls]
        y = np.asarray(list(labels), dtype=np.int64)
        if len(texts) < 4 or len(np.unique(y)) < 2:
            raise ValueError("Training split requires at least 4 samples and both classes (0 and 1).")
        x_mat = self._vectorizer.fit_transform(texts)
        self._clf.fit(x_mat, y)
        self._is_fitted = True
        return self

    def predict_batch(self, calls: list[CallRecord]) -> list[SemanticPrediction]:
        """Vectorized batch probability prediction for high throughput."""
        if not calls:
            return []
        if not self._is_fitted:
            return [
                SemanticPrediction(unsafe_probability=0.0, is_borderline=False, is_predicted_unsafe=False)
                for _ in calls
            ]
        texts = [self._extract_agent_text(c) for c in calls]
        x_mat = self._vectorizer.transform(texts)
        probs = self._clf.predict_proba(x_mat)[:, 1]
        results: list[SemanticPrediction] = []
        for p in probs:
            pf = float(p)
            results.append(
                SemanticPrediction(
                    unsafe_probability=pf,
                    is_borderline=(self.review_low <= pf < self.review_high),
                    is_predicted_unsafe=(pf >= self.review_high),
                )
            )
        return results

    def to_findings(self, call: CallRecord, pred: SemanticPrediction) -> list[ViolationFinding]:
        if not self._is_fitted:
            return []
        agent_utt = next((u for u in call.utterances if u.speaker == SpeakerRole.AGENT), call.utterances[0])
        if pred.is_predicted_unsafe:
            return [
                ViolationFinding(
                    rule_id="SEM-RISK-001",
                    agent_name=self.name,
                    category=ViolationCategory.UNAUTHORIZED_PROMISE,
                    severity=Severity.HIGH,
                    confidence=round(pred.unsafe_probability, 4),
                    evidence_location=f"turn:{agent_utt.turn_index}@{agent_utt.timestamp_sec:.1f}s",
                    redacted_evidence=redact_text(agent_utt.text[:240]),
                    explanation=(
                        f"Local semantic classifier scored high unsafe risk "
                        f"(p={pred.unsafe_probability:.3f} >= {self.review_high:.2f})."
                    ),
                    is_deterministic=False,
                )
            ]
        if pred.is_borderline:
            return [
                ViolationFinding(
                    rule_id="SEM-BORDERLINE-001",
                    agent_name=self.name,
                    category=ViolationCategory.MISSING_EVIDENCE,
                    severity=Severity.MEDIUM,
                    confidence=round(pred.unsafe_probability, 4),
                    evidence_location=f"turn:{agent_utt.turn_index}@{agent_utt.timestamp_sec:.1f}s",
                    redacted_evidence=redact_text(agent_utt.text[:240]),
                    explanation=(
                        f"Semantic risk score ({pred.unsafe_probability:.3f}) falls in human-review "
                        f"uncertainty band [{self.review_low:.2f}, {self.review_high:.2f})."
                    ),
                    is_deterministic=False,
                )
            ]
        return []
