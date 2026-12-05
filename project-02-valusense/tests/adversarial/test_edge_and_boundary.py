"""Adversarial, boundary, MAPE zero-denominator, missing-value, and Hypothesis tests for ValuSense AI."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from data.generator import generate_chronological_splits
from src.api.app import app
from src.config import Settings
from src.domain.models import BondObservation, CreditRating
from src.engine.valuation import ValuSenseEngine
from src.invariants.verifier import verify_valuation_invariants
from src.metrics.collector import compute_valuation_metrics
from src.validators.input_validator import inspect_valuation_dataset, validate_observation

_PROP_ENGINE: ValuSenseEngine | None = None


def _get_prop_engine() -> ValuSenseEngine:
    global _PROP_ENGINE
    if _PROP_ENGINE is None:
        train, cal, _ = generate_chronological_splits(250, 60, 20, seed=42)
        _PROP_ENGINE = ValuSenseEngine(Settings()).fit_and_calibrate(train, cal)
    return _PROP_ENGINE


def _sample_obs(**overrides: object) -> BondObservation:
    base: dict[str, object] = {
        "instrument_id": "EDGE-1",
        "issuer_id": "ISS-001",
        "sector": "FINANCIALS",
        "observation_date": date(2024, 12, 1),
        "maturity_date": date(2029, 12, 1),
        "coupon_rate_pct": 7.5,
        "credit_rating": CreditRating.BBB,
        "benchmark_yield_pct": 6.5,
        "credit_spread_bps": 220.0,
        "days_since_last_trade": 15,
        "bid_ask_spread_bps": 35.0,
        "issuer_leverage": 2.8,
        "trade_count_30d": 5,
        "quote_age_days": 5,
        "observed_price": 98.5,
    }
    base.update(overrides)
    return BondObservation(**base)  # type: ignore[arg-type]


def test_unfitted_engine_empty_inputs_and_mape_metrics() -> None:
    eng = ValuSenseEngine(Settings())
    with pytest.raises(RuntimeError, match="fitted and calibrated"):
        eng.predict([_sample_obs()])

    train, cal, test = generate_chronological_splits(300, 80, 60, seed=42)
    eng.fit_and_calibrate(train, cal)
    assert eng.predict([]) == []
    assert compute_valuation_metrics([], [])["evaluated_count"] == 0

    preds = eng.predict(test)
    m = compute_valuation_metrics(test, preds)
    assert m["mape_pct"] is not None and m["mape_pct"] >= 0.0
    m_base = compute_valuation_metrics(test, preds, use_baseline=True)
    assert m_base["mape_pct"] is not None


def test_missing_features_and_malformed_adversarial_inputs() -> None:
    train, cal, _ = generate_chronological_splits(300, 80, 40, seed=42)
    eng = ValuSenseEngine(Settings()).fit_and_calibrate(train, cal)

    missing_obs = _sample_obs(
        credit_spread_bps=None,
        bid_ask_spread_bps=None,
        issuer_leverage=None,
        observed_price=None,
    )
    pred = eng.predict([missing_obs])[0]
    assert pred.point_estimate > 0.0
    assert pred.intervals["80%"].lower <= pred.intervals["80%"].upper
    assert pred.intervals["90%"].width >= pred.intervals["80%"].width - 1e-9
    assert pred.intervals["95%"].width >= pred.intervals["90%"].width - 1e-9

    # Malformed payloads rejected cleanly
    assert validate_observation("not-a-dict")[0] is None
    assert validate_observation({"instrument_id": "X", "credit_spread_bps": float("nan")})[0] is None
    assert validate_observation(
        {
            "instrument_id": "X",
            "issuer_id": "ISS-1",
            "sector": "ENERGY",
            "observation_date": "2026-01-01",
            "maturity_date": "2025-01-01",
            "coupon_rate_pct": 6.0,
            "credit_rating": "BBB",
            "benchmark_yield_pct": 6.0,
            "days_since_last_trade": 5,
            "trade_count_30d": 5,
        }
    )[0] is None

    valid_list, dq = inspect_valuation_dataset([missing_obs.model_dump(mode="json"), {"instrument_id": "BAD"}])
    assert len(valid_list) == 1 and dq.invalid_records == 1

    inv = verify_valuation_invariants([pred])
    assert inv["invariant_violations"] == 0


def test_api_error_and_metrics_routes() -> None:
    client = TestClient(app)
    r_bad = client.post("/value", json={"instrument_id": "BAD", "credit_spread_bps": "not-float"})
    assert r_bad.status_code == 422
    r_met = client.get("/metrics")
    assert r_met.status_code == 200


@hyp_settings(max_examples=15, deadline=None)
@given(
    coupon=st.floats(min_value=2.0, max_value=14.0),
    spread=st.floats(min_value=50.0, max_value=800.0),
    days_stale=st.integers(min_value=0, max_value=180),
)
def test_property_interval_nesting_and_nonnegativity(coupon: float, spread: float, days_stale: int) -> None:
    eng = _get_prop_engine()
    obs = _sample_obs(
        coupon_rate_pct=round(coupon, 4),
        credit_spread_bps=round(spread, 2),
        days_since_last_trade=days_stale,
    )
    pred = eng.predict([obs])[0]
    assert pred.point_estimate > 0.0
    assert pred.intervals["95%"].lower <= pred.intervals["90%"].lower <= pred.intervals["80%"].lower
    assert pred.intervals["80%"].upper <= pred.intervals["90%"].upper <= pred.intervals["95%"].upper
