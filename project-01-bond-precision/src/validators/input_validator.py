"""Strict JSON/CSV term-sheet validator and data quality auditor."""

from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from src.domain.models import BondTermSheet, CouponFrequency


@dataclass
class BondValidationOutcome:
    valid: bool
    bond: BondTermSheet | None = None
    error_code: str | None = None
    error_message: str | None = None


@dataclass
class BondDataQualityReport:
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    duplicate_instrument_ids: int = 0
    missing_fields: int = 0
    invalid_dates: int = 0
    invalid_numeric: int = 0
    issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "duplicate_instrument_ids": self.duplicate_instrument_ids,
            "missing_fields": self.missing_fields,
            "invalid_dates": self.invalid_dates,
            "invalid_numeric": self.invalid_numeric,
            "data_completeness_pct": round(
                (self.valid_records / self.total_records * 100.0) if self.total_records else 0.0,
                4,
            ),
            "sample_issues": self.issues[:50],
        }


def _check_finite_numbers(raw: dict[str, Any]) -> str | None:
    for key in ("face_value", "coupon_rate", "yield_to_maturity", "market_clean_price", "demand_base_qty", "demand_price_elasticity"):
        val = raw.get(key)
        if val is None or val == "":
            continue
        try:
            fval = float(val)
        except (TypeError, ValueError):
            return f"Non-numeric field '{key}'"
        if not math.isfinite(fval):
            return f"Non-finite (NaN/Inf) value in '{key}'"
    return None


def validate_bond_payload(raw: Any) -> BondValidationOutcome:
    if not isinstance(raw, dict):
        return BondValidationOutcome(valid=False, error_code="MALFORMED_RECORD", error_message="Record must be a dict.")
    num_err = _check_finite_numbers(raw)
    if num_err:
        return BondValidationOutcome(valid=False, error_code="INVALID_NUMERIC", error_message=num_err)

    cleaned = dict(raw)
    if "frequency" in cleaned and isinstance(cleaned["frequency"], str) and cleaned["frequency"].isdigit():
        cleaned["frequency"] = int(cleaned["frequency"])
    for opt_k in ("first_coupon_date", "penultimate_coupon_date", "yield_to_maturity", "market_clean_price"):
        if cleaned.get(opt_k) == "":
            cleaned[opt_k] = None

    try:
        bond = BondTermSheet(**cleaned)
        return BondValidationOutcome(valid=True, bond=bond)
    except ValidationError as exc:
        msg = str(exc)
        code = "VALIDATION_ERROR"
        if "Field required" in msg:
            code = "MISSING_FIELD"
        elif "date" in msg.lower():
            code = "INVALID_DATE"
        return BondValidationOutcome(valid=False, error_code=code, error_message=msg)


def parse_bonds_csv(csv_text: str, max_bytes: int = 20 * 1024 * 1024) -> list[dict[str, Any]]:
    if len(csv_text.encode("utf-8")) > max_bytes:
        raise ValueError("CSV exceeds max allowed upload size.")
    reader = csv.DictReader(io.StringIO(csv_text))
    required = {"instrument_id", "face_value", "coupon_rate", "issue_date", "settlement_date", "maturity_date"}
    if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
        raise ValueError(f"CSV missing required columns: {sorted(required)}")
    return [dict(row) for row in reader]


def parse_bonds_json(json_text: str, max_bytes: int = 20 * 1024 * 1024) -> list[Any]:
    if len(json_text.encode("utf-8")) > max_bytes:
        raise ValueError("JSON exceeds max allowed upload size.")
    data = json.loads(json_text)
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return data
    raise ValueError("Expected JSON object or array of bond term sheets.")


def inspect_bond_dataset(raw_records: list[Any]) -> tuple[list[BondTermSheet], BondDataQualityReport]:
    report = BondDataQualityReport()
    valid_bonds: list[BondTermSheet] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(raw_records):
        report.total_records += 1
        out = validate_bond_payload(raw)
        if not out.valid or out.bond is None:
            report.invalid_records += 1
            if out.error_code == "MISSING_FIELD":
                report.missing_fields += 1
            elif out.error_code == "INVALID_DATE":
                report.invalid_dates += 1
            elif out.error_code == "INVALID_NUMERIC":
                report.invalid_numeric += 1
            report.issues.append(
                {
                    "index": idx,
                    "instrument_id": raw.get("instrument_id") if isinstance(raw, dict) else None,
                    "error_code": out.error_code,
                    "error_message": out.error_message,
                }
            )
            continue
        if out.bond.instrument_id in seen_ids:
            report.duplicate_instrument_ids += 1
            report.invalid_records += 1
            report.issues.append(
                {
                    "index": idx,
                    "instrument_id": out.bond.instrument_id,
                    "error_code": "DUPLICATE_INSTRUMENT_ID",
                    "error_message": f"Duplicate instrument_id '{out.bond.instrument_id}'.",
                }
            )
            continue
        seen_ids.add(out.bond.instrument_id)
        valid_bonds.append(out.bond)
        report.valid_records += 1
    _ = CouponFrequency.ANNUAL
    return valid_bonds, report
