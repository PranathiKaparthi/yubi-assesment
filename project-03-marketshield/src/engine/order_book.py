"""Deterministic event-driven Limit Order Book with strict price-time priority."""

from __future__ import annotations

import math
from collections import deque
from typing import Iterable

from src.domain.models import ExecutionFill, LimitOrder, OrderStatus, OrderType, Side


class LimitOrderBook:
    """Price-time priority order book guaranteeing no crossed resting book or overfills."""

    def __init__(self, maker_fee_bps: float = 1.0, taker_fee_bps: float = 3.0) -> None:
        self.maker_fee_bps = maker_fee_bps
        self.taker_fee_bps = taker_fee_bps
        self._bids: dict[float, deque[LimitOrder]] = {}
        self._asks: dict[float, deque[LimitOrder]] = {}
        self._orders: dict[str, LimitOrder] = {}
        self._open_by_participant: dict[str, set[str]] = {}
        self._seen_exec_ids: set[str] = set()
        self._seq = 0
        self._exec_seq = 0
        self.fills: list[ExecutionFill] = []
        self.illegal_transitions = 0

    def best_bid(self) -> float | None:
        active = [p for p, q in self._bids.items() if q]
        return max(active) if active else None

    def best_ask(self) -> float | None:
        active = [p for p, q in self._asks.items() if q]
        return min(active) if active else None

    def mid_price(self, fallback: float = 100.0) -> float:
        bb, ba = self.best_bid(), self.best_ask()
        if bb is not None and ba is not None:
            return 0.5 * (bb + ba)
        if bb is not None:
            return bb
        if ba is not None:
            return ba
        return fallback

    def spread(self) -> float | None:
        bb, ba = self.best_bid(), self.best_ask()
        if bb is not None and ba is not None:
            return round(ba - bb, 6)
        return None

    def top_imbalance(self, depth_levels: int = 3) -> float:
        """Order-book imbalance in [-1, 1]: (bid_vol - ask_vol) / (bid_vol + ask_vol)."""
        bid_prices = sorted((p for p, q in self._bids.items() if q), reverse=True)[:depth_levels]
        ask_prices = sorted(p for p, q in self._asks.items() if q)[:depth_levels]
        b_vol = sum(o.remaining_quantity for p in bid_prices for o in self._bids[p])
        a_vol = sum(o.remaining_quantity for p in ask_prices for o in self._asks[p])
        tot = b_vol + a_vol
        return (b_vol - a_vol) / tot if tot > 0 else 0.0

    def depth_snapshot(self, levels: int = 5) -> dict[str, list[tuple[float, int]]]:
        bid_p = sorted((p for p, q in self._bids.items() if q), reverse=True)[:levels]
        ask_p = sorted(p for p, q in self._asks.items() if q)[:levels]
        return {
            "bids": [(p, sum(o.remaining_quantity for o in self._bids[p])) for p in bid_p],
            "asks": [(p, sum(o.remaining_quantity for o in self._asks[p])) for p in ask_p],
        }

    def open_orders_for(self, participant_id: str) -> list[LimitOrder]:
        oids = self._open_by_participant.get(participant_id)
        if not oids:
            return []
        return [self._orders[oid] for oid in list(oids) if oid in self._orders]

    def submit_order(
        self,
        order_id: str,
        participant_id: str,
        side: Side,
        price: float,
        quantity: int,
        tick: int,
        order_type: OrderType = OrderType.LIMIT,
        is_toxic_flow: bool = False,
    ) -> tuple[LimitOrder, list[ExecutionFill]]:
        if order_id in self._orders:
            raise ValueError(f"Duplicate order_id rejected: {order_id}")
        if not math.isfinite(price) or price <= 0.0 or quantity <= 0:
            raise ValueError(f"Invalid order price={price} or quantity={quantity}")

        self._seq += 1
        order = LimitOrder(
            order_id=order_id,
            participant_id=participant_id,
            side=side,
            order_type=order_type,
            price=round(price, 4),
            quantity=quantity,
            tick_created=tick,
            sequence_no=self._seq,
            status=OrderStatus.NEW,
        )
        self._orders[order_id] = order

        new_fills: list[ExecutionFill] = []
        opp_book = self._asks if side == Side.BUY else self._bids

        # Price-time priority matching loop
        while order.remaining_quantity > 0:
            opp_prices = sorted(p for p, q in opp_book.items() if q) if side == Side.BUY else sorted((p for p, q in opp_book.items() if q), reverse=True)
            if not opp_prices:
                break
            best_opp = opp_prices[0]
            crosses = (
                order.order_type == OrderType.MARKET
                or (side == Side.BUY and order.price >= best_opp)
                or (side == Side.SELL and order.price <= best_opp)
            )
            if not crosses:
                break

            level_q = opp_book[best_opp]
            while level_q and order.remaining_quantity > 0:
                maker = level_q[0]
                if maker.remaining_quantity <= 0:
                    level_q.popleft()
                    continue
                fill_qty = min(order.remaining_quantity, maker.remaining_quantity)
                fill_px = maker.price
                notional = fill_px * fill_qty
                maker_fee = round(notional * self.maker_fee_bps / 10_000.0, 6)
                taker_fee = round(notional * self.taker_fee_bps / 10_000.0, 6)

                maker.filled_quantity += fill_qty
                order.filled_quantity += fill_qty
                if maker.remaining_quantity == 0:
                    maker.transition(OrderStatus.FILLED)
                    self._open_by_participant.get(maker.participant_id, set()).discard(maker.order_id)
                    level_q.popleft()
                else:
                    if maker.status != OrderStatus.PARTIALLY_FILLED:
                        maker.transition(OrderStatus.PARTIALLY_FILLED)

                self._exec_seq += 1
                exec_id = f"EXEC-{self._exec_seq:08d}"
                if exec_id in self._seen_exec_ids:
                    raise RuntimeError(f"Duplicate execution_id invariant breach: {exec_id}")
                self._seen_exec_ids.add(exec_id)

                fill = ExecutionFill(
                    execution_id=exec_id,
                    tick=tick,
                    maker_order_id=maker.order_id,
                    taker_order_id=order.order_id,
                    maker_id=maker.participant_id,
                    taker_id=order.participant_id,
                    taker_side=side,
                    price=fill_px,
                    quantity=fill_qty,
                    maker_fee=maker_fee,
                    taker_fee=taker_fee,
                    is_toxic_flow=is_toxic_flow,
                )
                self.fills.append(fill)
                new_fills.append(fill)

            if not level_q:
                opp_book.pop(best_opp, None)

        # Finalize taker order state
        if order.remaining_quantity == 0:
            order.transition(OrderStatus.FILLED)
        elif order.order_type == OrderType.MARKET:
            order.transition(OrderStatus.CANCELLED)
        else:
            order.transition(OrderStatus.PARTIALLY_FILLED if order.filled_quantity > 0 else OrderStatus.OPEN)
            own_book = self._bids if side == Side.BUY else self._asks
            own_book.setdefault(order.price, deque()).append(order)
            self._open_by_participant.setdefault(order.participant_id, set()).add(order.order_id)

        return order, new_fills

    def cancel_order(self, order_id: str) -> bool:
        order = self._orders.get(order_id)
        if order is None or order.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
            return False
        book = self._bids if order.side == Side.BUY else self._asks
        level = book.get(order.price)
        if level:
            book[order.price] = deque(o for o in level if o.order_id != order_id)
            if not book[order.price]:
                book.pop(order.price, None)
        order.transition(OrderStatus.CANCELLED)
        self._open_by_participant.get(order.participant_id, set()).discard(order.order_id)
        return True

    def cancel_all_for(self, participant_id: str) -> int:
        ids = [o.order_id for o in self.open_orders_for(participant_id)]
        return sum(1 for oid in ids if self.cancel_order(oid))

    def amend_order(
        self,
        order_id: str,
        new_price: float,
        new_quantity: int,
        tick: int,
    ) -> tuple[LimitOrder, list[ExecutionFill]]:
        if not math.isfinite(new_price) or new_price <= 0.0 or new_quantity <= 0:
            raise ValueError(f"Invalid amended order price={new_price} or quantity={new_quantity}")
        old = self._orders.get(order_id)
        if old is None or old.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
            raise ValueError(f"Cannot amend inactive order {order_id}")
        self.cancel_order(order_id)
        return self.submit_order(
            order_id=f"{order_id}_A{tick}",
            participant_id=old.participant_id,
            side=old.side,
            price=new_price,
            quantity=new_quantity,
            tick=tick,
        )

    def is_crossed(self) -> bool:
        bb, ba = self.best_bid(), self.best_ask()
        return bb is not None and ba is not None and bb >= ba

    def verify_price_time_priority(self) -> bool:
        for book in (self._bids, self._asks):
            for q in book.values():
                seqs: Iterable[int] = [o.sequence_no for o in q]
                if list(seqs) != sorted(seqs):
                    return False
        return True
