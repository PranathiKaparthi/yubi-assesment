"""Market-making quoting strategies and toxic-flow adverse-selection monitor."""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.domain.models import StrategyMode


@dataclass(frozen=True)
class QuoteDecision:
    bid_price: float
    ask_price: float
    bid_size: int
    ask_size: int
    reservation_price: float
    half_spread: float
    ewma_vol: float
    toxic_alert: bool


class MarketMakerStrategy:
    """Implements Fixed-Spread, Adaptive-Signal, and Avellaneda-Stoikov-inspired quoting."""

    def __init__(
        self,
        mode: StrategyMode,
        tick_size: float = 0.05,
        base_order_size: int = 5,
        max_abs_inventory: int = 100,
        gamma: float = 0.08,
        kappa: float = 1.5,
    ) -> None:
        self.mode = mode
        self.tick_size = tick_size
        self.base_order_size = base_order_size
        self.max_abs_inventory = max_abs_inventory
        self.gamma = gamma
        self.kappa = kappa
        self._ewma_var = 0.0004
        self._last_mid: float | None = None
        self._signed_flow_ewma = 0.0

    def _round_tick(self, px: float) -> float:
        return round(round(px / self.tick_size) * self.tick_size, 4)

    def observe_tick(self, mid: float, signed_net_taker_flow: float) -> tuple[float, bool]:
        if self._last_mid is not None and self._last_mid > 0.0:
            ret = (mid - self._last_mid) / self._last_mid
            self._ewma_var = 0.90 * self._ewma_var + 0.10 * (ret**2)
        self._last_mid = mid
        self._signed_flow_ewma = 0.75 * self._signed_flow_ewma + 0.25 * signed_net_taker_flow
        vol = math.sqrt(max(self._ewma_var, 1e-8))
        toxic_alert = abs(self._signed_flow_ewma) >= 8.0 or vol >= 0.008
        return vol, toxic_alert

    def compute_quotes(
        self,
        mid: float,
        inventory: int,
        imbalance: float,
        tick: int,
        total_ticks: int,
        signed_net_taker_flow: float = 0.0,
    ) -> QuoteDecision:
        vol, toxic_alert = self.observe_tick(mid, signed_net_taker_flow)

        if self.mode == StrategyMode.FIXED_SPREAD:
            half = 0.15
            res_px = mid
            b_sz = self.base_order_size
            a_sz = self.base_order_size
        elif self.mode == StrategyMode.ADAPTIVE_SIGNAL:
            # Inventory skew + order-book imbalance + volatility + toxic-flow widening
            vol_mult = 1.0 + min(4.0, vol * 250.0)
            toxic_mult = 1.6 if toxic_alert else 1.0
            half = max(0.10, 0.12 * vol_mult * toxic_mult)
            inv_ratio = inventory / max(1, self.max_abs_inventory)
            res_px = mid - inv_ratio * 0.45 + imbalance * 0.06
            b_sz = max(1, int(round(self.base_order_size * (1.0 - max(0.0, inv_ratio) * 0.7))))
            a_sz = max(1, int(round(self.base_order_size * (1.0 - max(0.0, -inv_ratio) * 0.7))))
        else:
            # Avellaneda-Stoikov-inspired reservation price & optimal spread
            tau = max(0.05, (total_ticks - tick) / max(1, total_ticks))
            sigma_px = max(0.05, vol * mid)
            res_px = mid - inventory * self.gamma * (sigma_px**2) * tau + imbalance * 0.04
            as_half = 0.5 * self.gamma * (sigma_px**2) * tau + (1.0 / self.gamma) * math.log(
                1.0 + self.gamma / self.kappa
            ) * 0.12
            toxic_mult = 1.75 if toxic_alert else 1.0
            half = max(0.10, as_half * toxic_mult)
            inv_ratio = inventory / max(1, self.max_abs_inventory)
            b_sz = max(1, int(round(self.base_order_size * (1.0 - max(0.0, inv_ratio) * 0.8))))
            a_sz = max(1, int(round(self.base_order_size * (1.0 - max(0.0, -inv_ratio) * 0.8))))

        bid_px = max(self.tick_size, self._round_tick(res_px - half))
        ask_px = max(bid_px + self.tick_size, self._round_tick(res_px + half))
        return QuoteDecision(
            bid_price=bid_px,
            ask_price=ask_px,
            bid_size=b_sz,
            ask_size=a_sz,
            reservation_price=round(res_px, 4),
            half_spread=round(0.5 * (ask_px - bid_px), 4),
            ewma_vol=round(vol, 6),
            toxic_alert=toxic_alert,
        )
