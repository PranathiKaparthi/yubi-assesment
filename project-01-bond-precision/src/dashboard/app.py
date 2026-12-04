"""BondPrecision Interactive Fixed-Income Pricing & Analytics Dashboard."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import Settings
from src.domain.models import (
    BondTermSheet,
    BusinessDayConvention,
    CouponFrequency,
    DayCountConvention,
    InterpolationMethod,
    StubType,
)
from src.engine.pricing import price_bond
from src.engine.yield_curve import YieldCurve, YieldCurvePoint
from src.main import run_sample_evaluation
from src.services.scenarios import run_yield_shock_scenarios

st.set_page_config(page_title="BondPrecision | Fixed-Income Engine", page_icon="📊", layout="wide")

settings = Settings.from_env()
base_dir = Path(__file__).resolve().parent.parent.parent
reports_dir = base_dir / "reports"

st.title("BondPrecision — High-Precision Bond Pricing & Risk Analytics")
st.info("SYNTHETIC & TEXTBOOK DATA NOTICE: Batch benchmark and sample portfolios use reproducible synthetic bonds alongside independent textbook fixtures.")

metrics_file = reports_dir / "metrics.json"
if not metrics_file.exists():
    with st.spinner("Running initial sample evaluation..."):
        run_sample_evaluation(settings)
metrics_data = json.loads(metrics_file.read_text(encoding="utf-8"))

tab_calc, tab_curve, tab_batch, tab_inv = st.tabs(
    ["Bond Pricing Calculator", "Yield Curve & Scenarios", "Batch Benchmarks & Speedup", "Invariant & Reference Audit"]
)

with tab_calc:
    st.subheader("Interactive Term-Sheet Input & Valuation")
    c1, c2, c3, c4 = st.columns(4)
    inst_id = c1.text_input("Instrument ID", value="BOND-DEMO-001")
    face_val = c2.number_input("Face Value", min_value=1.0, value=1000.0, step=100.0)
    cpn_pct = c3.number_input("Annual Coupon (%)", min_value=0.0, max_value=50.0, value=6.5, step=0.25)
    freq_label = c4.selectbox("Coupon Frequency", [("Semi-Annual (2)", 2), ("Annual (1)", 1), ("Quarterly (4)", 4), ("Monthly (12)", 12), ("Zero-Coupon (0)", 0)], format_func=lambda x: x[0])

    d1, d2, d3, d4 = st.columns(4)
    issue_dt = d1.date_input("Issue Date", value=date(2024, 1, 15))
    settle_dt = d2.date_input("Settlement Date", value=date(2025, 4, 15))
    mat_dt = d3.date_input("Maturity Date", value=date(2029, 1, 15))
    dc_opt = d4.selectbox("Day Count", [dc.value for dc in DayCountConvention], index=0)

    e1, e2, e3, e4 = st.columns(4)
    bdc_opt = e1.selectbox("Business Day Convention", [b.value for b in BusinessDayConvention], index=2)
    cal_opt = e2.selectbox("Holiday Calendar", ["NONE", "IN_RBI", "US_SIFMA", "TARGET"], index=1)
    stub_opt = e3.selectbox("Stub Period", [s.value for s in StubType], index=0)
    solve_mode = e4.radio("Input Mode", ["From Yield (%)", "From Clean Price"], horizontal=True)

    f1, f2, f3 = st.columns(3)
    ytm_in = f1.number_input("Yield to Maturity (%)", min_value=-50.0, max_value=200.0, value=7.0, step=0.1)
    price_in = f2.number_input("Market Clean Price", min_value=0.01, value=980.0, step=1.0)
    elast_in = f3.number_input("Demand Elasticity (ε_d)", min_value=-10.0, max_value=0.0, value=-1.25, step=0.05)

    try:
        eff_cpn = Decimal("0") if freq_label[1] == 0 else Decimal(str(round(cpn_pct / 100.0, 8)))
        bond = BondTermSheet(
            instrument_id=inst_id,
            face_value=Decimal(str(face_val)),
            coupon_rate=eff_cpn,
            issue_date=issue_dt,
            settlement_date=settle_dt,
            maturity_date=mat_dt,
            frequency=CouponFrequency(freq_label[1]),
            day_count=DayCountConvention(dc_opt),
            business_day_convention=BusinessDayConvention(bdc_opt),
            calendar_id=cal_opt,
            stub_type=StubType(stub_opt),
            yield_to_maturity=(ytm_in / 100.0) if solve_mode == "From Yield (%)" else None,
            market_clean_price=Decimal(str(price_in)) if solve_mode == "From Clean Price" else None,
            demand_price_elasticity=float(elast_in),
        )
        res = price_bond(bond, settings=settings)

        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("Clean Price", f"{float(res.clean_price):,.4f}", f"{float(res.clean_price_pct_par):.2f}% Par")
        k2.metric("Accrued Interest", f"{float(res.accrued_interest):,.4f}")
        k3.metric("Dirty Price", f"{float(res.dirty_price):,.4f}", f"{float(res.dirty_price_pct_par):.2f}% Par")
        k4.metric("YTM", f"{res.yield_to_maturity * 100:.4f}%", f"Conv: {res.ytm_converged}")
        k5.metric("Mod Duration / Mac", f"{res.modified_duration:.4f}", f"Mac: {res.macaulay_duration:.4f} yr")
        k6.metric("Convexity / DV01", f"{res.convexity:.2f}", f"DV01: {res.dv01:.4f}")

        st.caption(
            f"Demand Elasticity Model: ε_d = {res.demand_elasticity:.2f} | "
            f"Quantity Demanded at Clean Price = {res.demand_quantity_at_price:,.2f} units "
            "(explicitly distinct from Modified Duration interest-rate sensitivity)."
        )

        # Price vs Yield Chart + Scenarios
        scenarios = run_yield_shock_scenarios(bond)
        sdf = pd.DataFrame(scenarios)
        ch1, ch2 = st.columns(2)
        with ch1:
            fig_py = px.line(sdf, x="yield_to_maturity_pct", y=["clean_price", "dirty_price"], markers=True, title="Price vs Yield Curve")
            fig_py.update_layout(xaxis_title="Yield (%)", yaxis_title="Price")
            st.plotly_chart(fig_py, use_container_width=True)
        with ch2:
            fig_dem = px.line(sdf, x="clean_price", y="demand_quantity", markers=True, title="Demand Schedule Q(P) vs Clean Price")
            fig_dem.update_layout(xaxis_title="Clean Price", yaxis_title="Quantity Demanded")
            st.plotly_chart(fig_dem, use_container_width=True)

        st.subheader("Cash-Flow Schedule")
        cf_df = pd.DataFrame([c.model_dump(mode="json") for c in res.cash_flows])
        st.dataframe(cf_df, use_container_width=True, hide_index=True)

        dl1, dl2 = st.columns(2)
        dl1.download_button("Export Pricing Result (JSON)", data=json.dumps(res.model_dump(mode="json"), indent=2), file_name=f"{inst_id}_pricing.json", mime="application/json")
        dl2.download_button("Export Cash Flows (CSV)", data=cf_df.to_csv(index=False), file_name=f"{inst_id}_cashflows.csv", mime="text/csv")

    except Exception as exc:
        st.error(f"Validation / Pricing Error: {exc}")

with tab_curve:
    st.subheader("Zero-Rate Yield Curve Interpolation")
    interp = st.selectbox("Interpolation Method", [m.value for m in InterpolationMethod], index=2)
    shift_bps = st.slider("Parallel Yield Shift (bps)", -200, 200, 0, 25)
    pts = [YieldCurvePoint(0.25, 0.060), YieldCurvePoint(1.0, 0.064), YieldCurvePoint(2.0, 0.067), YieldCurvePoint(5.0, 0.071), YieldCurvePoint(10.0, 0.074), YieldCurvePoint(20.0, 0.076)]
    yc = YieldCurve(pts, method=InterpolationMethod(interp)).parallel_shift(shift_bps)
    grid = np.linspace(0.25, 20.0, 80)
    yc_df = pd.DataFrame({"Tenor (Years)": grid, "Zero Rate (%)": [yc.zero_rate(float(t)) * 100.0 for t in grid], "Discount Factor": [yc.discount_factor(float(t)) for t in grid]})
    fig_yc = go.Figure()
    fig_yc.add_trace(go.Scatter(x=yc_df["Tenor (Years)"], y=yc_df["Zero Rate (%)"], mode="lines", name="Interpolated Zero Rate (%)"))
    fig_yc.add_trace(go.Scatter(x=[p.tenor_years for p in pts], y=[(p.zero_rate + shift_bps / 10000.0) * 100.0 for p in pts], mode="markers", name="Pillar Tenors", marker=dict(size=9)))
    fig_yc.update_layout(xaxis_title="Tenor (Years)", yaxis_title="Zero Rate (%)")
    st.plotly_chart(fig_yc, use_container_width=True)

with tab_batch:
    st.subheader("Baseline vs Optimized Vectorized Batch Benchmarks")
    bench_csv = reports_dir / "benchmark_results.csv"
    if bench_csv.exists():
        bdf = pd.read_csv(bench_csv)
        st.dataframe(bdf, use_container_width=True, hide_index=True)
        fig_b = px.bar(bdf, x="workload_name", y="throughput_bonds_per_sec", color="mode", barmode="group", title="Throughput (Bonds/sec)")
        st.plotly_chart(fig_b, use_container_width=True)
    else:
        st.info("Run `python -m benchmarks.performance` to generate 1k / 10k / 100k benchmark charts.")

with tab_inv:
    st.subheader("Independent Reference & Invariant Verification")
    st.json(
        {
            "invariant_summary": metrics_data.get("invariant_summary"),
            "reference_accuracy_metrics": metrics_data.get("reference_accuracy_metrics"),
            "operational_metrics": metrics_data.get("operational_metrics"),
        }
    )
