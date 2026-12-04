"""Typed models for Limit Order Book, orders, fills, and strategy signals."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


class OrderStatus(str, Enum):
    NEW = "NEW"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class StrategyMode(str, Enum):
    FIXED_SPREAD = "FIXED_SPREAD"
    ADAPTIVE_SIGNAL = "ADAPTIVE_SIGNAL"
    AVELLANEDA_STOIKOV = "AVELLANEDA_STOIKOV"


ALLOWED_ORDER_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.NEW: frozenset({OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED}),
    OrderStatus.OPEN: frozenset({OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED, OrderStatus.CANCELLED}),
    OrderStatus.PARTIALLY_FILLED: frozenset({OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED, OrderStatus.CANCELLED}),
    OrderStatus.FILLED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
    OrderStatus.REJECTED: frozenset(),
}


class LimitOrder(BaseModel):
    model_config = ConfigDict(frozen=False)

    order_id: str
    participant_id: str
    side: Side
    order_type: OrderType = OrderType.LIMIT
    price: float = Field(gt=0.0)
    quantity: int = Field(gt=0)
    filled_quantity: int = Field(default=0, ge=0)
    tick_created: int = Field(ge=0)
    sequence_no: int = Field(default=0, ge=0)
    status: OrderStatus = OrderStatus.NEW

    @property
    def remaining_quantity(self) -> int:
        return self.quantity - self.filled_quantity

    def transition(self, new_status: OrderStatus) -> None:
        if new_status not in ALLOWED_ORDER_TRANSITIONS[self.status]:
            raise RuntimeError(f"Illegal order state transition {self.status} -> {new_status} for {self.order_id}")
        self.status = new_status


class ExecutionFill(BaseModel):
    model_config = ConfigDict(frozen=True)

    execution_id: str
    tick: int
    maker_order_id: str
    taker_order_id: str
    maker_id: str
    taker_id: str
    taker_side: Side
    price: float
    quantity: int
    maker_fee: float
    taker_fee: float
    is_toxic_flow: bool = False


class RiskConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    max_abs_inventory: int = 100
    max_order_size: int = 20
    max_loss_limit: float = 5_000.0
    stale_tick_threshold: int = 25
