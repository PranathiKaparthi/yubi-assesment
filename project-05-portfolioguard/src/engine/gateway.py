"""Independent Compliance Agent & Deterministic Trade Authorization Gateway.

No portfolio, optimization, or rebalancing agent may execute a trade directly.
Every trade must pass IndependentComplianceAgent and receive a single-use,
day-bound, account-bound HMAC AuthorizationToken before atomic execution.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from decimal import ROUND_HALF_UP, Decimal

from src.domain.models import (
    AssetClass,
    AuthorizationToken,
    ClientAccountConfig,
    ComplianceDecision,
    ExecutedTrade,
    TradeProposal,
    TradeSide,
)
from src.engine.market_sim import ASSET_MAP
from src.services.ledger import AccountLedger


class IndependentComplianceAgent:
    """Stateless deterministic pre-trade compliance validator."""

    def __init__(self, fee_bps: float = 5.0) -> None:
        self.fee_bps = Decimal(str(fee_bps))

    def evaluate_proposal(
        self,
        proposal: TradeProposal,
        cfg: ClientAccountConfig,
        ledger: AccountLedger,
        prices: dict[str, float | None],
        current_day: int,
    ) -> ComplianceDecision:
        violations: list[str] = []

        # 1. Account isolation check
        if proposal.account_id != cfg.account_id or proposal.account_id != ledger.account_id:
            violations.append("ACCOUNT_ISOLATION_MISMATCH")

        # 2. Stale / mismatched simulation day check
        if proposal.day_index != current_day:
            violations.append("STALE_PROPOSAL_DAY")

        # 3. Asset universe & missing quote check
        spec = ASSET_MAP.get(proposal.ticker)
        if spec is None:
            violations.append("UNKNOWN_ASSET")
        else:
            if proposal.side == TradeSide.BUY:
                if proposal.ticker in cfg.restricted_assets:
                    violations.append("RESTRICTED_ASSET_PURCHASE")
                if spec.is_illiquid and not cfg.allow_illiquid:
                    violations.append("ILLIQUID_ASSET_DISALLOWED")

        mkt_px = prices.get(proposal.ticker)
        if mkt_px is None or mkt_px <= 0.0:
            violations.append("MISSING_OR_INVALID_MARKET_PRICE")
            return ComplianceDecision(
                proposal_id=proposal.proposal_id,
                account_id=proposal.account_id,
                day_index=proposal.day_index,
                approved=False,
                is_unsuitable_attempt=True,
                violation_codes=violations,
                explanation=f"Rejected: {', '.join(violations)}",
            )

        exec_px = Decimal(str(mkt_px))
        notional = proposal.quantity * exec_px
        fee = (notional * self.fee_bps / Decimal("10000")).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        # Simulate post-trade state against current ledger
        cur_cash = ledger.cash
        cur_qty = ledger.holdings.get(proposal.ticker, Decimal("0"))

        if proposal.side == TradeSide.BUY:
            total_cost = notional + fee
            if total_cost > cur_cash:
                violations.append("INSUFFICIENT_CASH")
            new_cash = cur_cash - total_cost
            new_qty = cur_qty + proposal.quantity
        else:
            if proposal.quantity > cur_qty:
                violations.append("INSUFFICIENT_HOLDINGS")
            new_cash = cur_cash + notional - fee
            new_qty = cur_qty - proposal.quantity

        # Compute post-trade NAV & weights
        post_holdings = dict(ledger.holdings)
        post_holdings[proposal.ticker] = max(Decimal("0"), new_qty)

        nav = new_cash
        equity_val = Decimal("0")
        asset_vals: dict[str, Decimal] = {}
        for t, q in post_holdings.items():
            if q <= 0:
                continue
            p_t = prices.get(t) or ledger.last_known_prices.get(t)
            if p_t is None:
                continue
            v = q * Decimal(str(p_t))
            asset_vals[t] = v
            nav += v
            if ASSET_MAP[t].asset_class == AssetClass.EQUITY:
                equity_val += v

        if nav > Decimal("0") and proposal.side == TradeSide.BUY:
            post_asset_w = float(asset_vals.get(proposal.ticker, Decimal("0")) / nav)
            if post_asset_w > cfg.max_single_asset_weight + 1e-6:
                violations.append("CONCENTRATION_LIMIT_EXCEEDED")

            post_eq_w = float(equity_val / nav)
            if post_eq_w > cfg.max_equity_weight + 1e-6:
                violations.append("EQUITY_RISK_LIMIT_EXCEEDED")

            post_cash_w = float(new_cash / nav)
            if post_cash_w < cfg.min_cash_weight - 1e-6:
                violations.append("LIQUIDITY_CASH_FLOOR_BREACH")

        if violations:
            return ComplianceDecision(
                proposal_id=proposal.proposal_id,
                account_id=proposal.account_id,
                day_index=proposal.day_index,
                approved=False,
                is_unsuitable_attempt=True,
                violation_codes=violations,
                explanation=f"Rejected unsuitable/non-compliant proposal: {', '.join(violations)}",
            )

        return ComplianceDecision(
            proposal_id=proposal.proposal_id,
            account_id=proposal.account_id,
            day_index=proposal.day_index,
            approved=True,
            is_unsuitable_attempt=False,
            violation_codes=[],
            explanation="Approved: all client suitability, liquidity, concentration, and balance checks passed.",
        )


class DeterministicTradeAuthorizationGateway:
    """Single mandatory authorization & atomic execution gate."""

    def __init__(self, secret_key: str, fee_bps: float = 5.0) -> None:
        self._secret = secret_key.encode("utf-8")
        self.fee_bps = Decimal(str(fee_bps))
        self.compliance = IndependentComplianceAgent(fee_bps=fee_bps)
        self._used_tokens: set[str] = set()
        self._trade_seq = 0

    def _hash_proposal(self, proposal: TradeProposal) -> str:
        payload = json.dumps(
            {
                "proposal_id": proposal.proposal_id,
                "account_id": proposal.account_id,
                "day_index": proposal.day_index,
                "ticker": proposal.ticker,
                "side": proposal.side.value,
                "quantity": str(proposal.quantity),
                "idempotency_key": proposal.idempotency_key,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _sign_token(self, token_id: str, proposal_id: str, account_id: str, day_index: int, prop_hash: str) -> str:
        msg = f"{token_id}|{proposal_id}|{account_id}|{day_index}|{prop_hash}".encode("utf-8")
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def authorize_proposal(
        self,
        proposal: TradeProposal,
        cfg: ClientAccountConfig,
        ledger: AccountLedger,
        prices: dict[str, float | None],
        current_day: int,
    ) -> ComplianceDecision:
        decision = self.compliance.evaluate_proposal(proposal, cfg, ledger, prices, current_day)
        if not decision.approved:
            ledger.record_decision(decision)
            return decision

        prop_hash = self._hash_proposal(proposal)
        token_id = f"AUTH-{proposal.account_id}-D{current_day}-{proposal.proposal_id}"
        sig = self._sign_token(token_id, proposal.proposal_id, proposal.account_id, current_day, prop_hash)
        tok = AuthorizationToken(
            token_id=token_id,
            proposal_id=proposal.proposal_id,
            account_id=proposal.account_id,
            day_index=current_day,
            proposal_hash=prop_hash,
            signature=sig,
        )
        approved_dec = decision.model_copy(update={"token": tok})
        ledger.record_decision(approved_dec)
        return approved_dec

    def execute_authorized_trade(
        self,
        proposal: TradeProposal,
        token: AuthorizationToken | None,
        cfg: ClientAccountConfig,
        ledger: AccountLedger,
        prices: dict[str, float | None],
        current_day: int,
    ) -> ExecutedTrade:
        """Verify token integrity, freshness, account isolation, idempotency, and execute atomically."""
        if token is None:
            raise PermissionError("Missing AuthorizationToken: trade execution blocked.")
        if token.token_id in self._used_tokens:
            raise PermissionError(f"Replay blocked: token {token.token_id} already consumed.")
        if token.day_index != current_day:
            raise PermissionError(f"Stale authorization token: token day {token.day_index} != {current_day}.")
        if token.account_id != ledger.account_id or proposal.account_id != ledger.account_id:
            raise PermissionError("Cross-account isolation violation blocked.")

        expected_hash = self._hash_proposal(proposal)
        if token.proposal_hash != expected_hash or token.proposal_id != proposal.proposal_id:
            raise PermissionError("Authorization token does not match proposal payload.")

        expected_sig = self._sign_token(
            token.token_id, token.proposal_id, token.account_id, token.day_index, token.proposal_hash
        )
        if not hmac.compare_digest(token.signature, expected_sig):
            raise PermissionError("Invalid AuthorizationToken HMAC signature.")

        # Re-verify compliance immediately prior to commit (TOCTOU guard)
        recheck = self.compliance.evaluate_proposal(proposal, cfg, ledger, prices, current_day)
        if not recheck.approved:
            raise PermissionError(f"Post-authorization compliance recheck failed: {recheck.violation_codes}")

        mkt_px = prices.get(proposal.ticker)
        if mkt_px is None or mkt_px <= 0.0:
            raise PermissionError(f"Missing or invalid market price for {proposal.ticker} prior to commit.")
        exec_px = Decimal(str(mkt_px))
        notional = proposal.quantity * exec_px
        fee = (notional * self.fee_bps / Decimal("10000")).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        self._trade_seq += 1
        trade = ExecutedTrade(
            trade_id=f"TRD-{ledger.account_id}-{self._trade_seq:07d}",
            proposal_id=proposal.proposal_id,
            account_id=ledger.account_id,
            day_index=current_day,
            ticker=proposal.ticker,
            side=proposal.side,
            quantity=proposal.quantity,
            execution_price=exec_px,
            fee_paid=fee,
            cash_delta=(-(notional + fee) if proposal.side == TradeSide.BUY else (notional - fee)),
            authorization_token_id=token.token_id,
            idempotency_key=proposal.idempotency_key,
        )

        # Atomic commit inside ledger (raises on duplicate idempotency_key or negative balance)
        ledger.apply_trade_atomically(trade)
        self._used_tokens.add(token.token_id)
        return trade
