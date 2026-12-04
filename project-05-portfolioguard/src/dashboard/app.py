"""PortfolioGuard AI Multi-Account Portfolio & Compliance Console."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.generator import generate_client_accounts
from src.config import Settings
from src.services.simulator import SimulationOutput, run_portfolio_simulation

st.set_page_config(page_title="PortfolioGuard AI | Portfolio & Compliance", page_icon="💼", layout="wide")

settings = Settings.from_env()
base_dir = Path(__file__).resolve().parent.parent.parent
reports_dir = base_dir / "reports"

st.title("PortfolioGuard AI — Autonomous Portfolio Management & Compliance Gateway")
st.warning(
    "SIMULATED INVESTMENT DATA NOTICE: All 50 client accounts, 504 trading-day market prices, and portfolio returns "
    "are deterministic synthetic simulations. Compliance verification applies strictly to configured system rules."
)


@st.cache_resource
def load_sim() -> SimulationOutput:
    accounts = generate_client_accounts(num_accounts=settings.num_accounts, seed=settings.random_seed)
    return run_portfolio_simulation(accounts, settings=settings, inject_adversarial_proposals=True)


sim = load_sim()
agg = sim.aggregate_metrics
inv = sim.invariant_summary

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Accounts Managed", f"{agg['accounts_managed']}")
k2.metric("Executed Trades", f"{agg['executed_trades']:,}")
k3.metric("Blocked Unsuitable Proposals", f"{agg['rejected_unsuitable_proposals']:,}")
k4.metric("Executed Unsuitable Trades", f"{inv['executed_unsuitable_trades']}")
k5.metric("Mean Cum. Return", f"{agg['mean_account_cumulative_return'] * 100:.2f}%")
k6.metric("60/40 Benchmark Return", f"{agg['benchmark_60_40_cumulative_return'] * 100:.2f}%")

tab_all, tab_acc, tab_comp, tab_stress = st.tabs(
    ["50-Account Overview", "Individual Account Drill-Down", "Compliance & Gateway Audit", "10x Stress & Benchmarks"]
)

with tab_all:
    df_acc = pd.DataFrame(sim.account_metrics)
    prof_filter = st.multiselect("Filter Risk Profile", ["CONSERVATIVE", "MODERATE", "AGGRESSIVE"], default=["CONSERVATIVE", "MODERATE", "AGGRESSIVE"])
    filtered = df_acc[df_acc["risk_profile"].isin(prof_filter)]
    st.dataframe(filtered, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        fig_ret = px.scatter(
            filtered,
            x="annualized_volatility",
            y="cumulative_return",
            color="risk_profile",
            hover_data=["account_id", "sharpe_ratio", "max_drawdown"],
            title="Risk-Return Frontier Across 50 Accounts",
        )
        st.plotly_chart(fig_ret, use_container_width=True)
    with c2:
        fig_dd = px.histogram(filtered, x="max_drawdown", color="risk_profile", nbins=20, title="Max Drawdown Distribution")
        st.plotly_chart(fig_dd, use_container_width=True)

    st.download_button(
        "Download 50-Account Report (CSV)",
        data=df_acc.to_csv(index=False),
        file_name="portfolioguard_50_accounts.csv",
        mime="text/csv",
    )

with tab_acc:
    sel_id = st.selectbox("Select Client Account", options=sorted(sim.ledgers.keys()))
    ledger = sim.ledgers[sel_id]
    cfg = sim.accounts[sel_id]
    m = next(x for x in sim.account_metrics if x["account_id"] == sel_id)

    st.markdown(
        f"**Profile:** `{cfg.risk_profile.value}` | **Horizon:** `{cfg.investment_horizon_years} yrs` | "
        f"**Max Equity:** `{cfg.max_equity_weight:.0%}` | **Min Cash:** `{cfg.min_cash_weight:.0%}` | "
        f"**Restricted:** `{list(cfg.restricted_assets)}`"
    )
    a1, a2, a3, a4, a5 = st.columns(5)
    a1.metric("Ending NAV", f"${m['ending_nav']:,.2f}", f"{m['cumulative_return']*100:.2f}% Cum.")
    a2.metric("Cash Balance", f"${m['cash_balance']:,.2f}")
    a3.metric("Sharpe / Sortino", f"{m['sharpe_ratio']} / {m['sortino_ratio']}")
    a4.metric("95% VaR / CVaR", f"{m['var_95_daily']*100:.2f}% / {m['cvar_95_daily']*100:.2f}%")
    a5.metric("Max Drawdown", f"{m['max_drawdown']*100:.2f}%")

    # Normalized NAV vs 60/40 Benchmark
    nav_norm = [v / ledger.daily_nav_history[0] * 100.0 for v in ledger.daily_nav_history]
    fig_nav = go.Figure()
    fig_nav.add_trace(go.Scatter(y=nav_norm, name=f"{sel_id} (Normalized=100)"))
    fig_nav.add_trace(go.Scatter(y=sim.benchmark_nav_history, name="60/40 Benchmark (Normalized=100)", line=dict(dash="dash")))
    fig_nav.update_layout(title="Portfolio Performance vs 60/40 Benchmark (504 Trading Days)", xaxis_title="Trading Day", yaxis_title="Index (Base=100)")
    st.plotly_chart(fig_nav, use_container_width=True)

    st.subheader("Executed Transaction History")
    st.dataframe(pd.DataFrame([t.model_dump(mode="json") for t in ledger.executed_trades]), use_container_width=True, hide_index=True)

with tab_comp:
    st.subheader("Deterministic Compliance Gateway & Invariant Proof")
    st.json(inv)
    rej_rows = [
        d.model_dump(mode="json")
        for ledger in sim.ledgers.values()
        for d in ledger.decisions
        if not d.approved
    ]
    st.markdown(f"**Rejected Unsuitable Proposals ({len(rej_rows)} total — successfully prevented before execution):**")
    if rej_rows:
        st.dataframe(pd.DataFrame(rej_rows)[["proposal_id", "account_id", "day_index", "violation_codes", "explanation"]], use_container_width=True, hide_index=True)

with tab_stress:
    st.subheader("500-Account 10x Scalability & Benchmark Results")
    bench_csv = reports_dir / "benchmark_results.csv"
    if bench_csv.exists():
        st.dataframe(pd.read_csv(bench_csv), use_container_width=True, hide_index=True)
    stress_json = reports_dir / "stress_test_results.json"
    if stress_json.exists():
        st.json(json.loads(stress_json.read_text(encoding="utf-8")))
    else:
        st.info("Run `python -m benchmarks.stress_test` to execute the 500-account 10x scaling scenario.")
