"""Integration, invariant, and property-based tests for ValuSense AI."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from src.api.app import app
from src.main import run_sample_evaluation
from src.validators.input_validator import validate_observation


def test_sample_evaluation_and_api() -> None:
    payload = run_sample_evaluation()
    assert payload["invariant_summary"]["invariant_violations"] == 0
    assert payload["ml_conformal_metrics_all_test"]["mae"] < payload["baseline_metrics"]["mae"]

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    r = client.post(
        "/value",
        json={
            "instrument_id": "API-V1",
            "issuer_id": "ISS-UNSEEN-77",
            "sector": "ENERGY",
            "observation_date": "2024-12-01",
            "maturity_date": "2029-12-01",
            "coupon_rate_pct": 8.2,
            "credit_rating": "BB",
            "benchmark_yield_pct": 6.5,
            "credit_spread_bps": 320.0,
            "days_since_last_trade": 45,
            "bid_ask_spread_bps": 65.0,
            "issuer_leverage": 3.5,
            "trade_count_30d": 1,
            "quote_age_days": 20,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["human_review_recommended"] is True
    assert body["unseen_issuer"] is True


def test_malformed_and_nan_inputs_rejected() -> None:
    obs, err = validate_observation(
        {
            "instrument_id": "BAD",
            "issuer_id": "I1",
            "sector": "FIN",
            "observation_date": "2024-12-01",
            "maturity_date": "2024-11-01",
            "coupon_rate_pct": 5.0,
            "credit_rating": "A",
            "benchmark_yield_pct": 6.0,
            "days_since_last_trade": 10,
            "trade_count_30d": 2,
        }
    )
    assert obs is None and err is not None
    obs2, err2 = validate_observation({"coupon_rate_pct": math.nan})
    assert obs2 is None and err2 == "NON_FINITE_COUPON_RATE_PCT"


@hyp_settings(max_examples=20, derandomize=True, deadline=None)
@given(days=st.integers(min_value=0, max_value=300), age=st.integers(min_value=0, max_value=120))
def test_interval_ordering_invariant_under_varying_liquidity(days: int, age: int) -> None:
    client = TestClient(app)
    r = client.post(
        "/value",
        json={
            "instrument_id": "HYP-V1",
            "issuer_id": "ISS-001",
            "sector": "FINANCIALS",
            "observation_date": "2024-12-01",
            "maturity_date": "2028-12-01",
            "coupon_rate_pct": 7.0,
            "credit_rating": "BBB",
            "benchmark_yield_pct": 6.2,
            "days_since_last_trade": days,
            "trade_count_30d": 0 if days > 30 else 5,
            "quote_age_days": age,
        },
    )
    assert r.status_code == 200
    ivs = r.json()["intervals"]
    assert ivs["95%"]["lower"] <= ivs["90%"]["lower"] <= ivs["80%"]["lower"] <= r.json()["point_estimate"]
    assert r.json()["point_estimate"] <= ivs["80%"]["upper"] <= ivs["90%"]["upper"] <= ivs["95%"]["upper"]
