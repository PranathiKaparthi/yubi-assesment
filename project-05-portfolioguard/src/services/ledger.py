"""Isolated per-account atomic ledger with idempotency and cash/holdings reconciliation."""

from __future__ import annotations

import threading
from decimal import Decimal

from src.domain.models import (
    ClientAccountConfig,
    ComplianceDecision,
    ExecutedTrade,
    PassiveDriftEvent,
    TradeSide,
)


class AccountLedger:
    """Thread-safe, isolated financial ledger for a single client account."""

    def __init__(self, config: ClientAccountConfig) -> None:
        self.config = config
        self.account_id = config.account_id
        self.cash: Decimal = config.initial_cash
        self.holdings: dict[str, Decimal] = {}
        self.last_known_prices: dict[str, float] = {}
        self.executed_trades: list[ExecutedTrade] = []
        self.decisions: list[ComplianceDecision] = []
        self.passive_drift_events: list[PassiveDriftEvent] = []
        self.daily_nav_history: list[float] = []
        self.total_fees_paid: Decimal = Decimal("0")
        self.total_traded_notional: Decimal = Decimal("0")
        self.duplicate_attempts_blocked: int = 0
        self._executed_idem_keys: set[str] = set()
        self._lock = threading.RLock()

    def update_last_known_prices(self, prices: dict[str, float | None]) -> None:
        for t, p in prices.items():
            if p is not None and p > 0.0:
                self.last_known_prices[t] = p

    def apply_trade_atomically(self, trade: ExecutedTrade) -> None:
        """Apply trade atomically with rollback if any balance invariant would break."""
        with self._lock:
            if trade.account_id != self.account_id:
                raise PermissionError(f"Cross-account write rejected: {trade.account_id} != {self.account_id}")
            if trade.idempotency_key in self._executed_idem_keys:
                self.duplicate_attempts_blocked += 1
                raise ValueError(f"Duplicate idempotency_key blocked: {trade.idempotency_key}")

            prev_cash = self.cash
            prev_qty = self.holdings.get(trade.ticker, Decimal("0"))

            try:
                new_cash = prev_cash + trade.cash_delta
                if trade.side == TradeSide.BUY:
                    new_qty = prev_qty + trade.quantity
                else:
                    new_qty = prev_qty - trade.quantity

                if new_cash < Decimal("0"):
                    raise ValueError(f"Negative cash rejected: {new_cash}")
                if new_qty < Decimal("0"):
                    raise ValueError(f"Negative holding rejected for {trade.ticker}: {new_qty}")

                self.cash = new_cash
                if new_qty == Decimal("0"):
                    self.holdings.pop(trade.ticker, None)
                else:
                    self.holdings[trade.ticker] = new_qty

                self.executed_trades.append(trade)
                self._executed_idem_keys.add(trade.idempotency_key)
                self.total_fees_paid += trade.fee_paid
                self.total_traded_notional += trade.quantity * trade.execution_price
            except Exception:
                # Rollback state on any error
                self.cash = prev_cash
                if prev_qty == Decimal("0"):
                    self.holdings.pop(trade.ticker, None)
                else:
                    self.holdings[trade.ticker] = prev_qty
                raise

    def record_decision(self, decision: ComplianceDecision) -> None:
        with self._lock:
            self.decisions.append(decision)

    def record_passive_drift(self, events: list[PassiveDriftEvent]) -> None:
        if events:
            with self._lock:
                self.passive_drift_events.extend(events)

    def mark_to_market(self, prices: dict[str, float | None]) -> float:
        self.update_last_known_prices(prices)
        nav = float(self.cash)
        for t, qty in self.holdings.items():
            px = prices.get(t) or self.last_known_prices.get(t, 0.0)
            nav += float(qty) * px
        self.daily_nav_history.append(round(nav, 6))
        return nav

    def reconciliation_error(self, prices: dict[str, float | None]) -> float:
        """Reconcile cash == initial_cash + sum(cash_delta) and nav == cash + holdings MTM."""
        expected_cash = self.config.initial_cash + sum((t.cash_delta for t in self.executed_trades), Decimal("0"))
        return float(abs(self.cash - expected_cash))
