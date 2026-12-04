# MarketShield — Mandatory AI Assistance Audit Log

## Incident 1 — O(N²) Full Order-History Scan in `open_orders_for()`

- **AI Tool Used:** Antigravity Agentic Assistant
- **Task Performed:** Implementing `LimitOrderBook` (`src/engine/order_book.py`).
- **Generated Implementation:** `open_orders_for(participant_id)` filtered `[o for o in self._orders.values() if o.participant_id == participant_id and o.status in (...)]`.
- **Incorrect Assumption / Defect Identified:** Assumed scanning `self._orders` would be fast. Because `cancel_all_for()` and `RiskManager` called `open_orders_for()` multiple times per tick while `self._orders` retained all historical orders, runtime grew quadratically ($O(N^2)$), taking `105.94s` for `2,000` ticks and threatening the `180s` limit.
- **How Discovered:** Observed `elapsed_s=105.937` in `task-474.log` during `src.main run`.
- **Corrected Implementation:** Added `self._open_by_participant: dict[str, set[str]]` maintained on `OPEN`, `FILLED`, and `CANCELLED` transitions, reducing lookup to $O(\text{open\_orders})$.
- **Actual Verification Result:** `src.main run` dropped from `105.94s` to `16.81s` (`3.73s` single-strategy `2,000` ticks); `20,000` ticks finished in `57.38s`; `4/4` pytest passed with `0` invariant violations.
