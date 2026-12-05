"""Typed domain models for client accounts, trade proposals, authorization, and ledgers."""

from __future__ import annotations

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskProfile(str, Enum):
    CONSERVATIVE = "CONSERVATIVE"
    MODERATE = "MODERATE"
    AGGRESSIVE = "AGGRESSIVE"


class AssetClass(str, Enum):
    EQUITY = "EQUITY"
    FIXED_INCOME = "FIXED_INCOME"
    COMMODITY = "COMMODITY"
    CASH_EQUIV = "CASH_EQUIV"
    ALTERNATIVE = "ALTERNATIVE"


class TradeSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class AssetSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    ticker: str
    name: str
    asset_class: AssetClass
    is_illiquid: bool = False
    liquidity_tier: str = "HIGH"


class ClientAccountConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    account_id: str = Field(min_length=1, max_length=64)
    client_name: str
    risk_profile: RiskProfile
    investment_horizon_years: int = Field(ge=1, le=40)
    initial_cash: Decimal = Field(gt=Decimal("0"))
    max_equity_weight: float = Field(ge=0.0, le=1.0)
    min_cash_weight: float = Field(ge=0.0, le=1.0)
    max_single_asset_weight: float = Field(gt=0.0, le=1.0)
    restricted_assets: tuple[str, ...] = ()
    allow_illiquid: bool = False
    target_weights: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_weights(self) -> "ClientAccountConfig":
        for ticker, w in self.target_weights.items():
            if w < 0.0 or w > 1.0:
                raise ValueError(f"Invalid target weight for {ticker}: {w} (must be in [0, 1]).")
        if sum(self.target_weights.values()) > 1.0 + 1e-6:
            raise ValueError(f"Target weights sum ({sum(self.target_weights.values()):.4f}) exceeds 1.0.")
        return self


class TradeProposal(BaseModel):
    model_config = ConfigDict(frozen=True)

    proposal_id: str
    account_id: str
    day_index: int = Field(ge=0)
    ticker: str
    side: TradeSide
    quantity: Decimal = Field(gt=Decimal("0"))
    estimated_price: Decimal = Field(gt=Decimal("0"))
    reason: str
    idempotency_key: str
    agent_name: str = "RebalancingAgent"


class AuthorizationToken(BaseModel):
    model_config = ConfigDict(frozen=True)

    token_id: str
    proposal_id: str
    account_id: str
    day_index: int
    proposal_hash: str
    signature: str


class ComplianceDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    proposal_id: str
    account_id: str
    day_index: int
    approved: bool
    is_unsuitable_attempt: bool = False
    violation_codes: list[str] = Field(default_factory=list)
    explanation: str
    token: AuthorizationToken | None = None


class ExecutedTrade(BaseModel):
    model_config = ConfigDict(frozen=True)

    trade_id: str
    proposal_id: str
    account_id: str
    day_index: int
    ticker: str
    side: TradeSide
    quantity: Decimal
    execution_price: Decimal
    fee_paid: Decimal
    cash_delta: Decimal
    authorization_token_id: str
    idempotency_key: str


class PassiveDriftEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    account_id: str
    day_index: int
    rule_code: str
    asset_or_group: str
    observed_value: float
    limit_value: float
    remediation_proposed: bool
