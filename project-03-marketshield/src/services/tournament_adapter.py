"""Extensible adapter interface for the official Yubi Market-Making Tournament.

STATUS: AWAITING_OFFICIAL_SPEC
Official Yubi tournament endpoints, authentication scheme, and wire protocol
were not provided in the local challenge artifacts. No endpoints or rules are
invented here.
"""

from __future__ import annotations

from typing import Any, Protocol


class TournamentExchangeAdapter(Protocol):
    status: str

    def connect(self) -> None:
        ...

    def submit_quote(self, bid: float, ask: float, bid_size: int, ask_size: int) -> dict[str, Any]:
        ...


class OfficialYubiTournamentAdapterStub:
    """Explicit placeholder awaiting official Yubi tournament API specification."""

    status: str = "AWAITING_OFFICIAL_INTEGRATION"

    def connect(self) -> None:
        raise NotImplementedError(
            "Official Yubi tournament API specification is unavailable; "
            "all MarketShield execution runs strictly inside the deterministic simulator."
        )

    def submit_quote(self, bid: float, ask: float, bid_size: int, ask_size: int) -> dict[str, Any]:
        raise NotImplementedError(
            "Official Yubi tournament API specification is unavailable."
        )
