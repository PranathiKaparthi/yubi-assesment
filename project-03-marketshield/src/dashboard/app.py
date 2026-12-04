"""MarketShield Adversarial Market-Making & Risk Analytics Dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import Settings
from src.domain.models import RiskConfig, StrategyMode
from src.engine.adversarial_sim import generate_adversarial_event_stream, run_market_making_simulation

st.set_page_config(page_title="MarketShield | Adversarial MM Console", page_icon="🛡️", layout="wide")

settings = Settings.from_env()
base_dir = Path(__file__).resolve().parent.parent.parent
reports_dir = base_dir / "reports"

st.title("MarketShield — Adversarial Market-Making & Risk Engine")
st.warning(
    "SIMULATED EXCHANGE NOTICE: All trading executes strictly within the deterministic LOB simulator. "
    "Tournament integration status: AWAITING_OFFICIAL_SPEC."
)

st.sidebar.header("Adversarial Scenario Controls")
sel_mode = st.sidebar.selectbox("Active Strategy", [m.value for m in StrategyMode], index=2)
sim_ticks = st.sidebar.slider("Simulation Ticks", 500, 3000, 1500, 250)
adv_int = st.sidebar.slider("Toxic / Informed Flow Intensity", 0.0, 2.0, 1.0, 0.2)
seed_in = st.sidebar.number_input("Random Seed", value=42, step=1)
max_inv = st.sidebar.slider("Max |Inventory| Limit", 20, 200, 100, 10)

events = generate_adversarial_event_stream(ticks=sim_ticks, seed=int(seed_in), adversarial_intensity=float(adv_int))
rcfg = RiskConfig(max_abs_inventory=max_inv, max_order_size=20, max_loss_limit=5000.0, stale_tick_threshold=25)
all_runs = [run_market_making_simulation(events, m, settings=settings, risk_config=rcfg) for m in StrategyMode]
active_run = next(r for r in all_runs if r.mode.value == sel_mode)
am = active_run.metrics

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Net P&L (After Fees)", f"${am['net_pnl_after_fees']:,.2f}")
c2.metric("Gross Spread Capture", f"${am['gross_spread_capture']:,.2f}")
c3.metric("Adverse Selection (5-tick)", f"${am['adverse_selection_cost_5tick']:,.2f}")
c4.metric("Max Drawdown", f"{am['max_drawdown']*100:.2f}%")
c5.metric("Max |Inventory|", f"{am['max_abs_inventory_observed']} / {max_inv}")
c6.metric("Invariant Violations", f"{active_run.invariant_summary['invariant_violations']}")

tab_live, tab_comp, tab_hist, tab_bench = st.tabs(
    ["Live LOB & Quotes", "Strategy Comparison & OOS", "Trading History & Invariants", "Benchmarks"]
)

with tab_live:
    tdf = pd.DataFrame(active_run.timeline)
    col1, col2 = st.columns(2)
    with col1:
        fig_px = go.Figure()
        fig_px.add_trace(go.Scatter(x=tdf["tick"], y=tdf["mid_price"], name="Mid Price"))
        fig_px.add_trace(go.Scatter(x=tdf["tick"], y=tdf["bid_quote"], name="MM Bid", line=dict(dash="dot")))
        fig_px.add_trace(go.Scatter(x=tdf["tick"], y=tdf["ask_quote"], name="MM Ask", line=dict(dash="dot")))
        fig_px.update_layout(title="Market Price & Dynamic MM Quotes", xaxis_title="Tick", yaxis_title="Price ($)")
        st.plotly_chart(fig_px, use_container_width=True)
    with col2:
        fig_pnl = px.line(tdf, x="tick", y="net_pnl", title="Cumulative Net P&L After Fees ($)")
        st.plotly_chart(fig_pnl, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.plotly_chart(px.line(tdf, x="tick", y="inventory", title="Inventory Trajectory (Shares)"), use_container_width=True)
    with col4:
        depth = active_run.final_book_depth
        b_df = pd.DataFrame(depth["bids"], columns=["price", "qty"]).assign(side="BID") if depth["bids"] else pd.DataFrame(columns=["price", "qty", "side"])
        a_df = pd.DataFrame(depth["asks"], columns=["price", "qty"]).assign(side="ASK") if depth["asks"] else pd.DataFrame(columns=["price", "qty", "side"])
        d_df = pd.concat([b_df, a_df], ignore_index=True)
        if not d_df.empty:
            st.plotly_chart(px.bar(d_df, x="price", y="qty", color="side", title="Simulated LOB Depth Snapshot"), use_container_width=True)

with tab_comp:
    st.subheader("Identical-Scenario Strategy Comparison")
    comp_df = pd.DataFrame([r.metrics for r in all_runs])
    st.dataframe(comp_df, use_container_width=True, hide_index=True)
    st.download_button("Download Comparison (JSON)", data=json.dumps([r.metrics for r in all_runs], indent=2), file_name="marketshield_comparison.json", mime="application/json")

with tab_hist:
    st.subheader("Invariant Verification & Recent Execution Fills")
    st.json(active_run.invariant_summary)
    fills_df = pd.DataFrame([f.model_dump(mode="json") for f in active_run.fills[-100:]])
    st.dataframe(fills_df, use_container_width=True, hide_index=True)

with tab_bench:
    bench_csv = reports_dir / "benchmark_results.csv"
    if bench_csv.exists():
        st.dataframe(pd.read_csv(bench_csv), use_container_width=True, hide_index=True)
    else:
        st.info("Run `python -m benchmarks.performance` and `python -m benchmarks.stress_test` to view throughput benchmarks.")
