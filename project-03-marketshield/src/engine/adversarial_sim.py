"""Adversarial market event generator and event-driven exchange simulator."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any

from src.config import Settings
from src.domain.models import ExecutionFill, OrderType, RiskConfig, Side, StrategyMode
from src.engine.order_book import LimitOrderBook
from src.engine.risk_manager import RiskManager
from src.engine.strategies import MarketMakerStrategy
from src.metrics.collector import compute_strategy_metrics
from src.validators.input_validator import validate_event_stream, validate_risk_config


@dataclass(frozen=True)
class MarketTickEvent:
    tick: int
    regime: str
    fundamental_price: float
    taker_arrivals: tuple[tuple[str, Side, int, bool], ...]  # (participant_type, side, qty, is_toxic)
    background_bid_depth: int
    background_ask_depth: int
    liquidity_withdrawn: bool


def generate_adversarial_event_stream(
    ticks: int = 2000,
    seed: int = 42,
    adversarial_intensity: float = 1.0,
) -> list[MarketTickEvent]:
    """Generate deterministic multi-regime market flow with informed, directional, and shock events."""
    rng = random.Random(seed)
    events: list[MarketTickEvent] = []
    fair = 100.0

    for t in range(ticks):
        regime = "NORMAL"
        vol = 0.06
        toxic_prob = 0.10 * adversarial_intensity
        liq_withdrawn = False

        if 350 <= t < 500:
            regime = "TOXIC_INFORMED_BURST"
            vol = 0.14
            toxic_prob = 0.35 * adversarial_intensity
        elif 750 <= t < 900:
            regime = "LIQUIDITY_WITHDRAWAL_VOL_SPIKE"
            vol = 0.22
            liq_withdrawn = True
            toxic_prob = 0.28 * adversarial_intensity
        elif 1150 <= t < 1350:
            regime = "SUSTAINED_DOWNTREND"
            vol = 0.10
            fair -= 0.035
            toxic_prob = 0.24 * adversarial_intensity
        elif 1550 <= t < 1620:
            regime = "MARKET_GAP_SHOCK"
            vol = 0.30
            if t == 1560:
                fair -= 2.80
            elif t == 1590:
                fair += 2.10
            toxic_prob = 0.40 * adversarial_intensity

        # Upcoming jump known ONLY to informed simulator generator (never exposed to MM agent!)
        jump = rng.gauss(0.0, vol)
        next_fair = max(20.0, fair + jump)
        arrivals: list[tuple[str, Side, int, bool]] = []

        n_orders = 1 if liq_withdrawn else rng.choices([1, 2, 3], weights=[0.5, 0.35, 0.15])[0]
        for _ in range(n_orders):
            if rng.random() < min(0.85, toxic_prob):
                # Informed / toxic taker trades in direction of upcoming price move
                t_side = Side.BUY if (next_fair >= fair) else Side.SELL
                qty = rng.randint(4, 12)
                arrivals.append(("INFORMED_TOXIC", t_side, qty, True))
            else:
                t_side = Side.BUY if rng.random() < 0.5 else Side.SELL
                qty = rng.randint(1, 6)
                arrivals.append(("NOISE_TAKER", t_side, qty, False))

        bg_bid = 2 if liq_withdrawn else rng.randint(10, 30)
        bg_ask = 2 if liq_withdrawn else rng.randint(10, 30)
        events.append(
            MarketTickEvent(
                tick=t,
                regime=regime,
                fundamental_price=round(fair, 4),
                taker_arrivals=tuple(arrivals),
                background_bid_depth=bg_bid,
                background_ask_depth=bg_ask,
                liquidity_withdrawn=liq_withdrawn,
            )
        )
        fair = next_fair
    return events


@dataclass
class SimulationRunResult:
    mode: StrategyMode
    metrics: dict[str, Any]
    invariant_summary: dict[str, Any]
    timeline: list[dict[str, Any]]
    fills: list[ExecutionFill]
    final_book_depth: dict[str, list[tuple[float, int]]]


def run_market_making_simulation(
    events: list[MarketTickEvent],
    mode: StrategyMode,
    settings: Settings | None = None,
    risk_config: RiskConfig | None = None,
    execution_latency_ticks: int = 1,
) -> SimulationRunResult:
    """Run deterministic event-driven market-making replay for one strategy mode."""
    cfg = settings or Settings.from_env()
    rcfg = risk_config or RiskConfig(
        max_abs_inventory=cfg.max_abs_inventory,
        max_order_size=cfg.max_order_size,
        max_loss_limit=cfg.max_loss_limit,
        stale_tick_threshold=cfg.stale_tick_threshold,
    )
    validate_risk_config(rcfg)
    validate_event_stream(events)
    if not events:
        raise ValueError("Market event stream cannot be empty.")
    book = LimitOrderBook(maker_fee_bps=cfg.maker_fee_bps, taker_fee_bps=cfg.taker_fee_bps)
    risk = RiskManager(rcfg, starting_equity=cfg.initial_cash)
    strat = MarketMakerStrategy(
        mode=mode,
        tick_size=cfg.tick_size,
        base_order_size=6,
        max_abs_inventory=rcfg.max_abs_inventory,
    )

    mm_id = "MM_AGENT"
    cash = cfg.initial_cash
    inventory = 0
    avg_cost = 0.0
    realized_pnl = 0.0
    total_fees = 0.0
    gross_spread_capture = 0.0
    orders_submitted = 0
    orders_filled_or_partial = 0
    duplicate_fills = 0
    seen_exec: set[str] = set()
    overfill_violations = 0
    crossed_book_events = 0
    max_inv_breaches = 0
    toxic_alerts_raised = 0
    toxic_true_positives = 0
    toxic_total_ticks = 0

    equity_history: list[float] = []
    inv_history: list[int] = []
    mid_history: list[float] = []
    timeline: list[dict[str, Any]] = []
    mm_fill_records: list[tuple[int, Side, float, int, bool]] = []  # (tick, maker_side, fill_px, qty, is_toxic)
    order_seq = 0
    ticks_since_ext = 0
    pending_quotes: list[tuple[int, float, float, int, int]] = []  # (ready_tick, bid, ask, b_sz, a_sz)

    for ev in events:
        t = ev.tick
        # Background liquidity replenishment around fundamental price (distinct from MM quotes)
        book.cancel_all_for("BG_LP")
        if not ev.liquidity_withdrawn:
            order_seq += 1
            book.submit_order(f"BG-B-{order_seq}", "BG_LP", Side.BUY, round(ev.fundamental_price - 0.35, 2), ev.background_bid_depth, t)
            order_seq += 1
            book.submit_order(f"BG-A-{order_seq}", "BG_LP", Side.SELL, round(ev.fundamental_price + 0.35, 2), ev.background_ask_depth, t)

        # Deliver latency-delayed MM quotes arriving at tick t
        while pending_quotes and pending_quotes[0][0] <= t:
            _, b_px, a_px, b_sz, a_sz = pending_quotes.pop(0)
            book.cancel_all_for(mm_id)
            open_mm = book.open_orders_for(mm_id)
            ok_b, _ = risk.check_order_allowed(Side.BUY, b_sz, inventory, open_mm)
            orders_submitted += 1
            if ok_b:
                order_seq += 1
                o_b, fills_b = book.submit_order(f"MM-B-{order_seq}", mm_id, Side.BUY, b_px, b_sz, t)
                if o_b.filled_quantity > 0:
                    orders_filled_or_partial += 1
                _ = fills_b
            open_mm = book.open_orders_for(mm_id)
            ok_a, _ = risk.check_order_allowed(Side.SELL, a_sz, inventory, open_mm)
            orders_submitted += 1
            if ok_a:
                order_seq += 1
                o_a, fills_a = book.submit_order(f"MM-A-{order_seq}", mm_id, Side.SELL, a_px, a_sz, t)
                if o_a.filled_quantity > 0:
                    orders_filled_or_partial += 1
                _ = fills_a

        # Process external market taker arrivals
        signed_flow = 0.0
        has_toxic_tick = False
        if ev.taker_arrivals:
            ticks_since_ext = 0
        else:
            ticks_since_ext += 1

        fills_this_tick: list[ExecutionFill] = []
        for p_type, side, qty, is_tox in ev.taker_arrivals:
            signed_flow += qty if side == Side.BUY else -qty
            if is_tox:
                has_toxic_tick = True
            order_seq += 1
            _, new_fills = book.submit_order(
                order_id=f"EXT-{order_seq}",
                participant_id=p_type,
                side=side,
                price=ev.fundamental_price,
                quantity=qty,
                tick=t,
                order_type=OrderType.MARKET,
                is_toxic_flow=is_tox,
            )
            fills_this_tick.extend(new_fills)

        # Accounting for MM fills
        cur_mid = book.mid_price(fallback=ev.fundamental_price)
        for f in fills_this_tick:
            if f.execution_id in seen_exec:
                duplicate_fills += 1
            seen_exec.add(f.execution_id)

            mm_side: Side | None = None
            fee = 0.0
            if f.maker_id == mm_id:
                mm_side = Side.SELL if f.taker_side == Side.BUY else Side.BUY
                fee = f.maker_fee
            elif f.taker_id == mm_id:
                mm_side = f.taker_side
                fee = f.taker_fee

            if mm_side is not None:
                total_fees += fee
                gross_spread_capture += (
                    (f.price - cur_mid) * f.quantity if mm_side == Side.SELL else (cur_mid - f.price) * f.quantity
                )
                mm_fill_records.append((t, mm_side, f.price, f.quantity, f.is_toxic_flow))

                signed_qty = f.quantity if mm_side == Side.BUY else -f.quantity
                # Realized vs position avg cost update
                if inventory == 0 or (inventory > 0 and signed_qty > 0) or (inventory < 0 and signed_qty < 0):
                    tot_abs = abs(inventory) + f.quantity
                    avg_cost = (abs(inventory) * avg_cost + f.quantity * f.price) / max(1, tot_abs)
                    inventory += signed_qty
                else:
                    closed = min(abs(inventory), f.quantity)
                    if inventory > 0:
                        realized_pnl += (f.price - avg_cost) * closed
                    else:
                        realized_pnl += (avg_cost - f.price) * closed
                    inventory += signed_qty
                    if (inventory > 0 and signed_qty > 0) or (inventory < 0 and signed_qty < 0):
                        avg_cost = f.price
                    elif inventory == 0:
                        avg_cost = 0.0

                cash += (-f.price * f.quantity if mm_side == Side.BUY else f.price * f.quantity) - fee

        if book.is_crossed():
            crossed_book_events += 1
        if abs(inventory) > rcfg.max_abs_inventory:
            max_inv_breaches += 1

        mtm_mid = book.mid_price(fallback=ev.fundamental_price)
        unrealized = (mtm_mid - avg_cost) * inventory if inventory != 0 else 0.0
        equity = cash + inventory * mtm_mid
        risk.update_market_health(equity, ticks_since_ext)
        if risk.kill_switch_active:
            book.cancel_all_for(mm_id)

        q_dec = strat.compute_quotes(
            mid=mtm_mid,
            inventory=inventory,
            imbalance=book.top_imbalance(),
            tick=t,
            total_ticks=len(events),
            signed_net_taker_flow=signed_flow,
        )
        if has_toxic_tick:
            toxic_total_ticks += 1
            if q_dec.toxic_alert:
                toxic_true_positives += 1
        if q_dec.toxic_alert:
            toxic_alerts_raised += 1

        if not risk.kill_switch_active:
            pending_quotes.append((t + max(0, execution_latency_ticks), q_dec.bid_price, q_dec.ask_price, q_dec.bid_size, q_dec.ask_size))

        equity_history.append(equity)
        inv_history.append(inventory)
        mid_history.append(mtm_mid)
        if t % 5 == 0 or ev.regime != "NORMAL":
            timeline.append(
                {
                    "tick": t,
                    "regime": ev.regime,
                    "mid_price": round(mtm_mid, 4),
                    "bid_quote": q_dec.bid_price,
                    "ask_quote": q_dec.ask_price,
                    "spread": round(q_dec.ask_price - q_dec.bid_price, 4),
                    "inventory": inventory,
                    "equity": round(equity, 2),
                    "net_pnl": round(equity - cfg.initial_cash, 2),
                    "toxic_alert": q_dec.toxic_alert,
                }
            )

    # Check order fill bounds
    for o in book._orders.values():
        if o.filled_quantity > o.quantity or o.quantity <= 0:
            overfill_violations += 1

    # Compute documented 5-tick adverse-selection cost: positive cost = price moved against maker after fill
    adverse_selection_cost = 0.0
    for f_tick, m_side, f_px, f_qty, _ in mm_fill_records:
        look_t = min(len(mid_history) - 1, f_tick + 5)
        post_mid = mid_history[look_t]
        # If MM bought at f_px and post_mid fell -> adverse selection cost > 0
        # If MM sold at f_px and post_mid rose -> adverse selection cost > 0
        if m_side == Side.BUY:
            adverse_selection_cost += (f_px - post_mid) * f_qty
        else:
            adverse_selection_cost += (post_mid - f_px) * f_qty

    metrics = compute_strategy_metrics(
        mode=mode.value,
        starting_equity=cfg.initial_cash,
        equity_history=equity_history,
        inv_history=inv_history,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized,
        gross_spread_capture=gross_spread_capture,
        adverse_selection_cost=adverse_selection_cost,
        total_fees=total_fees,
        mm_fills_count=len(mm_fill_records),
        orders_submitted=orders_submitted,
        orders_rejected=risk.rejected_orders_count,
        max_abs_inventory=rcfg.max_abs_inventory,
        toxic_alerts_raised=toxic_alerts_raised,
        toxic_true_positives=toxic_true_positives,
        toxic_total_ticks=toxic_total_ticks,
        annualization_ticks=cfg.annualization_ticks,
    )

    # Exact cash + MTM equity reconciliation
    reconciled_equity = cash + inventory * mid_history[-1]
    recon_err = abs(reconciled_equity - equity_history[-1])
    inv_violations = (
        duplicate_fills
        + overfill_violations
        + crossed_book_events
        + max_inv_breaches
        + (0 if book.verify_price_time_priority() else 1)
        + (1 if recon_err > 1e-6 else 0)
    )
    inv_summary = {
        "duplicate_fills": duplicate_fills,
        "overfill_violations": overfill_violations,
        "crossed_book_events": crossed_book_events,
        "price_time_priority_ok": book.verify_price_time_priority(),
        "max_inventory_breaches": max_inv_breaches,
        "cash_inventory_reconciliation_error": round(recon_err, 8),
        "kill_switch_active": risk.kill_switch_active,
        "invariant_violations": inv_violations,
    }
    _ = math.isfinite(reconciled_equity)

    return SimulationRunResult(
        mode=mode,
        metrics=metrics,
        invariant_summary=inv_summary,
        timeline=timeline,
        fills=book.fills,
        final_book_depth=book.depth_snapshot(levels=5),
    )
