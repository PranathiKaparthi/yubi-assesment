"""Unit tests for ValuSense feature pipeline, conformal calibration, and leakage guards."""

from __future__ import annotations

import pytest

from data.generator import generate_chronological_splits
from src.config import Settings
from src.engine.valuation import ValuSenseEngine
from src.metrics.collector import compute_valuation_metrics
from src.validators.input_validator import verify_chronological_no_leakage


def test_chronological_leakage_guard_rejects_overlap() -> None:
    train, cal, test = generate_chronological_splits(100, 40, 40, seed=42)
    verify_chronological_no_leakage(train, cal, test)
    # Swap a future observation into train -> must raise
    with pytest.raises(ValueError, match="Chronological leakage"):
        verify_chronological_no_leakage(train + [test[0]], cal, test)


def test_insufficient_calibration_data_rejected() -> None:
    train, cal, _ = generate_chronological_splits(100, 25, 25, seed=42)
    eng = ValuSenseEngine(Settings(min_calibration_samples=30))
    with pytest.raises(ValueError, match="Insufficient calibration data"):
        eng.fit_and_calibrate(train, cal[:10])


def test_conformal_coverage_and_ood_warnings() -> None:
    train, cal, test = generate_chronological_splits(500, 200, 200, seed=42)
    eng = ValuSenseEngine(Settings())
    eng.fit_and_calibrate(train, cal)
    preds = eng.predict(test)
    assert len(preds) == len(test)
    # In-distribution subset should achieve near-nominal 90% coverage
    in_dist = [(o, p) for o, p in zip(test, preds) if not o.is_shock_regime and not p.is_ood]
    m = compute_valuation_metrics([o for o, _ in in_dist], [p for _, p in in_dist])
    assert m["intervals"]["90%"]["empirical_coverage"] >= 0.80
    assert m["intervals"]["95%"]["empirical_coverage"] >= 0.85
    # Unseen issuers & shock regimes trigger human review
    ood_preds = [p for o, p in zip(test, preds) if o.issuer_id.startswith("ISS-UNSEEN")]
    assert all(p.human_review_recommended and p.unseen_issuer for p in ood_preds)
