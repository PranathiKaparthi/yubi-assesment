"""Unit tests for compliance gateway, ledger atomicity, and financial metrics."""

from __future__ import annotations

from decimal import Decimal

import pytest

from data.generator import generate_client_accounts
from src.domain.models import TradeProposal, TradeSide
from src.engine.gateway import DeterministicTradeAuthorizationGateway
from src.services.ledger import AccountLedger


def test_compliance_gateway_blocks_restricted_insufficient_cash_and_illiquid() -> None:
    acc = generate_client_accounts(5, seed=1)[0]  # Conservative: restricts BOND_HY, EQ_EM, ALT_ILLIQ
    ledger = AccountLedger(acc)
    gw = DeterministicTradeAuthorizationGateway("secret", fee_bps=5.0)
    prices: dict[str, float | None] = {"BOND_HY": 95.0, "ALT_ILLIQ": 100.0, "EQ_LARGE": 100.0, "TBILL_LIQ": 100.0}

    # 1) Restricted asset
    p_rest = TradeProposal(
        proposal_id="P1", account_id=acc.account_id, day_index=0, ticker="BOND_HY",
        side=TradeSide.BUY, quantity=Decimal("10"), estimated_price=Decimal("95"),
        reason="test", idempotency_key="K1",
    )
    d1 = gw.authorize_proposal(p_rest, acc, ledger, prices, current_day=0)
    assert d1.approved is False
    assert "RESTRICTED_ASSET_PURCHASE" in d1.violation_codes

    # 2) Illiquid asset
    p_ill = p_rest.model_copy(update={"proposal_id": "P2", "ticker": "ALT_ILLIQ", "idempotency_key": "K2"})
    d2 = gw.authorize_proposal(p_ill, acc, ledger, prices, current_day=0)
    assert d2.approved is False
    assert "ILLIQUID_ASSET_DISALLOWED" in d2.violation_codes

    # 3) Insufficient cash
    p_cash = p_rest.model_copy(
        update={"proposal_id": "P3", "ticker": "TBILL_LIQ", "quantity": Decimal("999999999"), "idempotency_key": "K3"}
    )
    d3 = gw.authorize_proposal(p_cash, acc, ledger, prices, current_day=0)
    assert d3.approved is False
    assert "INSUFFICIENT_CASH" in d3.violation_codes


def test_gateway_blocks_stale_replay_tampered_and_cross_account_tokens() -> None:
    accs = generate_client_accounts(2, seed=2)
    l0 = AccountLedger(accs[0])
    l1 = AccountLedger(accs[1])
    gw = DeterministicTradeAuthorizationGateway("secret", fee_bps=5.0)
    prices: dict[str, float | None] = {"BOND_GOVT": 100.0}

    prop = TradeProposal(
        proposal_id="P-OK", account_id=accs[0].account_id, day_index=5, ticker="BOND_GOVT",
        side=TradeSide.BUY, quantity=Decimal("10"), estimated_price=Decimal("100"),
        reason="valid", idempotency_key="IDEM-OK",
    )
    dec = gw.authorize_proposal(prop, accs[0], l0, prices, current_day=5)
    assert dec.approved and dec.token is not None

    # Stale day rejected
    with pytest.raises(PermissionError, match="Stale"):
        gw.execute_authorized_trade(prop, dec.token, accs[0], l0, prices, current_day=6)

    # Cross-account isolation rejected
    with pytest.raises(PermissionError, match="Cross-account"):
        gw.execute_authorized_trade(prop, dec.token, accs[1], l1, prices, current_day=5)

    # Tampered signature rejected
    bad_tok = dec.token.model_copy(update={"signature": "0" * 64})
    with pytest.raises(PermissionError, match="HMAC"):
        gw.execute_authorized_trade(prop, bad_tok, accs[0], l0, prices, current_day=5)

    # Valid execution succeeds, then replay fails
    tr = gw.execute_authorized_trade(prop, dec.token, accs[0], l0, prices, current_day=5)
    assert tr.quantity == Decimal("10")
    with pytest.raises(PermissionError, match="Replay"):
        gw.execute_authorized_trade(prop, dec.token, accs[0], l0, prices, current_day=5)
