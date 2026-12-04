"""Adversarial, concurrency, and property-based tests for PortfolioGuard AI."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from data.generator import generate_client_accounts
from src.domain.models import ExecutedTrade, TradeSide
from src.services.ledger import AccountLedger


def test_concurrent_duplicate_trade_idempotency() -> None:
    acc = generate_client_accounts(1, seed=7)[0]
    ledger = AccountLedger(acc)
    trade = ExecutedTrade(
        trade_id="T1", proposal_id="P1", account_id=acc.account_id, day_index=0,
        ticker="BOND_GOVT", side=TradeSide.BUY, quantity=Decimal("10"),
        execution_price=Decimal("100"), fee_paid=Decimal("0.5"),
        cash_delta=Decimal("-1000.5"), authorization_token_id="AUTH-1",
        idempotency_key="IDEM-CONC-1",
    )

    def _apply(_: int) -> bool:
        try:
            ledger.apply_trade_atomically(trade)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_apply, range(16)))

    assert sum(1 for o in outcomes if o) == 1
    assert len(ledger.executed_trades) == 1
    assert ledger.duplicate_attempts_blocked == 15


@hyp_settings(max_examples=25, derandomize=True)
@given(qty=st.decimals(min_value=Decimal("1"), max_value=Decimal("500"), places=2))
def test_ledger_rollback_on_negative_cash_or_holdings(qty: Decimal) -> None:
    acc = generate_client_accounts(1, seed=9)[0]
    ledger = AccountLedger(acc)
    init_cash = ledger.cash
    # Attempt selling unowned asset -> must roll back and leave cash untouched
    bad_sell = ExecutedTrade(
        trade_id="T-BAD", proposal_id="P-BAD", account_id=acc.account_id, day_index=0,
        ticker="EQ_LARGE", side=TradeSide.SELL, quantity=qty,
        execution_price=Decimal("100"), fee_paid=Decimal("0.5"),
        cash_delta=qty * Decimal("100") - Decimal("0.5"),
        authorization_token_id="AUTH-X", idempotency_key="IDEM-BAD",
    )
    with pytest.raises(ValueError):
        ledger.apply_trade_atomically(bad_sell)
    assert ledger.cash == init_cash
    assert ledger.holdings == {}
