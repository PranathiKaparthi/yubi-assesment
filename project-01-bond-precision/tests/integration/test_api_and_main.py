"""Integration tests for BondPrecision CLI and FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.app import app
from src.main import run_sample_evaluation


def test_run_sample_evaluation_and_api() -> None:
    payload = run_sample_evaluation()
    assert payload["invariant_summary"]["invariant_violations"] == 0
    assert payload["reference_accuracy_metrics"]["max_absolute_pricing_error"] < 1e-6

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    r = client.post(
        "/price",
        json={
            "instrument_id": "API-BOND-1",
            "face_value": "1000",
            "coupon_rate": "0.07",
            "issue_date": "2024-01-15",
            "settlement_date": "2025-04-15",
            "maturity_date": "2029-01-15",
            "frequency": 2,
            "yield_to_maturity": 0.065,
        },
    )
    assert r.status_code == 200
    assert r.json()["result"]["dirty_price"] >= r.json()["result"]["clean_price"]

    csv_bytes = (
        b"instrument_id,face_value,coupon_rate,issue_date,settlement_date,maturity_date,yield_to_maturity\n"
        b"CSV-B1,1000,0.06,2024-01-01,2025-01-01,2028-01-01,0.06\n"
    )
    r_csv = client.post("/price/batch?fmt=csv", files={"file": ("bonds.csv", csv_bytes, "text/csv")})
    assert r_csv.status_code == 200
    assert "CSV-B1" in r_csv.text
