"""Cross-bond and batch invariant verification suite."""

from __future__ import annotations

from typing import Any

from src.domain.models import BondPricingResult


def verify_batch_invariants(results: list[BondPricingResult]) -> dict[str, Any]:
    """Verify invariants across all priced bonds and report exact violation count."""
    violations: list[dict[str, Any]] = []
    for res in results:
        for ic in res.invariant_checks:
            if not ic.passed:
                violations.append(
                    {
                        "instrument_id": res.instrument_id,
                        "invariant_id": ic.invariant_id,
                        "message": ic.message,
                        "observed_diff": ic.observed_diff,
                    }
                )
    return {
        "total_bonds_checked": len(results),
        "total_checks_executed": sum(len(r.invariant_checks) for r in results),
        "invariant_violations": len(violations),
        "violations": violations[:50],
    }
