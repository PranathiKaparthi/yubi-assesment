"""Batch invariant verifier for ValuSense AI predictions."""

from __future__ import annotations

from typing import Any

from src.domain.models import ValuationPrediction


def verify_valuation_invariants(predictions: list[ValuationPrediction]) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    for pred in predictions:
        for ic in pred.invariant_checks:
            if not ic.passed:
                violations.append(
                    {
                        "instrument_id": pred.instrument_id,
                        "invariant_id": ic.invariant_id,
                        "message": ic.message,
                    }
                )
        if (pred.is_ood or pred.stale_quote) and not pred.human_review_recommended:
            violations.append(
                {
                    "instrument_id": pred.instrument_id,
                    "invariant_id": "INV-OOD-OR-STALE-REVIEW",
                    "message": "OOD or stale quote must trigger human_review_recommended.",
                }
            )
    return {
        "predictions_checked": len(predictions),
        "invariant_violations": len(violations),
        "violations": violations[:30],
    }
