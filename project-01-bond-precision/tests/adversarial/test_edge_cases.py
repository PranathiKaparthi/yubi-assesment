"""Adversarial and malformed input tests for BondPrecision."""

from __future__ import annotations

import math

from src.validators.input_validator import inspect_bond_dataset, validate_bond_payload


def test_malformed_duplicates_and_extreme_inputs() -> None:
    bad_records = [
        {"instrument_id": "BAD-DATE", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2026-01-01", "settlement_date": "2025-01-01", "maturity_date": "2028-01-01"},
        {"instrument_id": "BAD-NAN", "face_value": math.nan, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2025-01-01", "maturity_date": "2028-01-01"},
        {"instrument_id": "BAD-YIELD", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2025-01-01", "maturity_date": "2028-01-01", "yield_to_maturity": -1.5},
        {"instrument_id": "DUP-1", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2025-01-01", "maturity_date": "2028-01-01"},
        {"instrument_id": "DUP-1", "face_value": 1000, "coupon_rate": 0.05, "issue_date": "2024-01-01", "settlement_date": "2025-01-01", "maturity_date": "2028-01-01"},
    ]
    valid, dq = inspect_bond_dataset(bad_records)
    assert len(valid) == 1
    assert dq.duplicate_instrument_ids == 1
    assert dq.invalid_records == 4
    assert validate_bond_payload("corrupted").valid is False
