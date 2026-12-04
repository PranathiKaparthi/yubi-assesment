"""Real-time risk management, outstanding-exposure checks, stale data guard, and kill switch."""

from __future__ import annotations

from src.domain.models import LimitOrder, RiskConfig, Side


class RiskManager:
    """Enforces position, order-size, drawdown/loss, stale-data, and kill-switch invariants."""

    def __init__(self, config: RiskConfig, starting_equity: float) -> None:
        self.config = config
        self.starting_equity = starting_equity
        self.kill_switch_active = False
        self.kill_switch_reason: str | None = None
        self.stale_data_paused = False
        self.rejected_orders_count = 0
        self.risk_limit_violations = 0

    def update_market_health(
        self,
        current_equity: float,
        ticks_since_external_flow: int,
    ) -> None:
        loss = self.starting_equity - current_equity
        if loss >= self.config.max_loss_limit and not self.kill_switch_active:
            self.activate_kill_switch(f"LOSS_LIMIT_BREACHED({loss:.2f}>={self.config.max_loss_limit:.2f})")
        self.stale_data_paused = ticks_since_external_flow > self.config.stale_tick_threshold

    def activate_kill_switch(self, reason: str) -> None:
        self.kill_switch_active = True
        self.kill_switch_reason = reason

    def check_order_allowed(
        self,
        side: Side,
        quantity: int,
        current_inventory: int,
        open_orders: list[LimitOrder],
    ) -> tuple[bool, str]:
        if quantity <= 0:
            self.rejected_orders_count += 1
            return False, "NON_POSITIVE_QUANTITY"
        if quantity > self.config.max_order_size:
            self.rejected_orders_count += 1
            return False, "MAX_ORDER_SIZE_EXCEEDED"
        if self.stale_data_paused:
            self.rejected_orders_count += 1
            return False, "STALE_MARKET_DATA"

        # Kill switch blocks ALL risk-increasing orders (and blocks new quoting)
        if self.kill_switch_active:
            is_risk_reducing = (current_inventory > 0 and side == Side.SELL and quantity <= current_inventory) or (
                current_inventory < 0 and side == Side.BUY and quantity <= abs(current_inventory)
            )
            if not is_risk_reducing:
                self.rejected_orders_count += 1
                return False, f"KILL_SWITCH_ACTIVE({self.kill_switch_reason})"

        open_buy_qty = sum(o.remaining_quantity for o in open_orders if o.side == Side.BUY)
        open_sell_qty = sum(o.remaining_quantity for o in open_orders if o.side == Side.SELL)

        if side == Side.BUY:
            worst_long = current_inventory + open_buy_qty + quantity
            if worst_long > self.config.max_abs_inventory:
                self.rejected_orders_count += 1
                return False, f"MAX_LONG_EXPOSURE_EXCEEDED({worst_long}>{self.config.max_abs_inventory})"
        else:
            worst_short = current_inventory - open_sell_qty - quantity
            if abs(worst_short) > self.config.max_abs_inventory:
                self.rejected_orders_count += 1
                return False, f"MAX_SHORT_EXPOSURE_EXCEEDED({worst_short}<-{self.config.max_abs_inventory})"

        return True, "OK"
