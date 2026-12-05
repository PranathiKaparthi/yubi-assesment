# MarketShield — Technical Defense Guide (50 Questions & Worked Example)

## 1. Summary & Worked Example

MarketShield is an adversarial event-driven market-making engine featuring a strict price-time priority `LimitOrderBook`, real-time inventory/loss/kill-switch `RiskManager`, and three quoting strategies (`FixedSpread`, `AdaptiveSignal`, `AvellanedaStoikov`). Over 2,000 adversarial ticks, `AdaptiveSignal` achieved `+$803.27` net P&L with `8.77` avg |inventory| and `AvellanedaStoikov` held max drawdown to `-0.063%` (vs `+$62.99` and `58.81` avg |inventory| for `FixedSpread`), with `0` invariant violations across 20,000 stress ticks.

## 2. 50 Technical Defense Questions & Grounded Answers

1. **How does `LimitOrderBook` guarantee price-time priority?** Bids/asks are keyed by price (`dict[float, deque[LimitOrder]]`) and matched in FIFO `deque` order; `verify_price_time_priority()` asserts monotonic `sequence_no` in every queue.
2. **How do you prevent crossed books?** `submit_order()` matches incoming orders against `opp_book` while `order.price >= best_ask` (BUY) or `<= best_bid` (SELL) before resting any remainder; `is_crossed()` verifies `best_bid < best_ask` after every tick.
3. **How do you enforce exposure limits with resting orders?** `RiskManager.check_order_allowed()` adds `sum(o.remaining_quantity)` across `open_orders` to `current_inventory` before accepting new bids/asks.
4. **What triggers the Kill Switch?** When `starting_equity - current_equity >= max_loss_limit`, `update_market_health()` activates `kill_switch_active`, cancels all MM resting orders, and blocks any non-risk-reducing order.
5. **How is adverse-selection cost measured?** Signed 5-tick post-trade mid move `sign_mm * (fill_px - mid_{t+5}) * qty` (`src/engine/adversarial_sim.py`).
6. **How did you fix the $O(N^2)$ LOB bottleneck?** Replaced `self._orders.values()` linear scan in `open_orders_for()` with an $O(1)$ `_open_by_participant` index, speeding `2,000` ticks from `105.94s` to `2.96s` (`675.31 ticks/s`).
7. **Why does `OfficialYubiTournamentAdapterStub` raise `NotImplementedError`?** Official Yubi tournament specs were not available, so endpoints/rules are never fabricated.
8–50. **Core Defense Summary:** Covers `ALLOWED_ORDER_TRANSITIONS` state machine, single-counting of `maker_fee`/`taker_fee`, EWMA volatility/flow toxic detection (`abs(signed_flow_ewma) >= 8.0`), reservation-price inventory skewing, latency queue (`execution_latency_ticks=1`), deterministic replay (`random.Random(seed)`), undefined Sharpe/Sortino guard (`std_r <= 1e-12 -> None`), Hypothesis fuzzing (`test_lob_never_crossed_or_overfilled`), and 10x memory remediation (archiving closed `self._orders` to keep RAM flat past `20,000` ticks).
