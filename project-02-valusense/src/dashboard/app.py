"""ValuSense AI Illiquid Asset Valuation & Conformal Uncertainty Dashboard."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.generator import generate_chronological_splits
from src.config import Settings
from src.domain.models import BondObservation, CreditRating
from src.engine.valuation import ValuSenseEngine
from src.main import run_sample_evaluation

st.set_page_config(page_title="ValuSense AI | Illiquid Valuation", page_icon="📐", layout="wide")

settings = Settings.from_env()
base_dir = Path(__file__).resolve().parent.parent.parent
reports_dir = base_dir / "reports"

st.title("ValuSense AI — Illiquid Asset Valuation & Uncertainty Calibration")
st.warning("SYNTHETIC DATA NOTICE: Calibration and test evaluations use reproducible synthetic corporate bond data; synthetic coverage does not prove real-market accuracy.")


@st.cache_resource
def get_engine_and_test() -> tuple[ValuSenseEngine, list[BondObservation]]:
    train, cal, test = generate_chronological_splits(n_train=900, n_cal=350, n_test=350, seed=settings.random_seed)
    eng = ValuSenseEngine(settings).fit_and_calibrate(train, cal)
    return eng, test


engine, test_obs = get_engine_and_test()
test_preds = engine.predict(test_obs)

metrics_file = reports_dir / "metrics.json"
if not metrics_file.exists():
    run_sample_evaluation(settings)
mdata = json.loads(metrics_file.read_text(encoding="utf-8"))
ml_m = mdata["ml_conformal_metrics_all_test"]
norm_m = mdata["ml_conformal_metrics_exchangeable_in_dist"]
base_m = mdata["baseline_metrics"]

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("ML MAE (Test)", f"{ml_m['mae']:.3f}", f"Baseline: {base_m['mae']:.3f}")
k2.metric("ML R²", f"{ml_m['r2']:.4f}", f"Baseline: {base_m['r2']:.4f}")
k3.metric("90% Empirical Cov (In-Dist)", f"{norm_m['intervals']['90%']['empirical_coverage']*100:.1f}%")
k4.metric("95% Empirical Cov (In-Dist)", f"{norm_m['intervals']['95%']['empirical_coverage']*100:.1f}%")
k5.metric("Invariant Violations", f"{mdata['invariant_summary']['invariant_violations']}")

tab_val, tab_cal, tab_shock = st.tabs(["Interactive Valuation & Comparables", "Calibration & Residuals", "Market-Shock & Benchmarks"])

with tab_val:
    st.subheader("Live Asset Valuation & Prediction Intervals")
    c1, c2, c3, c4 = st.columns(4)
    rating = c1.selectbox("Credit Rating", [r.value for r in CreditRating], index=3)
    sector = c2.selectbox("Sector", ["FINANCIALS", "INFRASTRUCTURE", "ENERGY", "MANUFACTURING", "TELECOM"])
    tenor_yrs = c3.slider("Years to Maturity", 1.0, 15.0, 5.0, 0.5)
    cpn_pct = c4.number_input("Coupon (%)", 0.5, 20.0, 7.5, 0.25)

    d1, d2, d3, d4 = st.columns(4)
    bench_y = d1.number_input("Benchmark Yield (%)", 1.0, 15.0, 6.5, 0.25)
    spread_bps = d2.number_input("Credit Spread (bps)", 10.0, 2000.0, 240.0, 10.0)
    days_trade = d3.slider("Days Since Last Trade", 0, 365, 35)
    quote_age = d4.slider("Quote Age (Days)", 0, 90, 10)

    issuer_in = st.text_input("Issuer ID (use ISS-UNSEEN-99 to test OOD unseen-issuer warning)", value="ISS-005")
    obs = BondObservation(
        instrument_id="LIVE-ILLIQ-001",
        issuer_id=issuer_in,
        sector=sector,
        observation_date=date(2024, 12, 1),
        maturity_date=date(2024, 12, 1) + timedelta(days=int(tenor_yrs * 365.25)),
        coupon_rate_pct=cpn_pct,
        credit_rating=CreditRating(rating),
        benchmark_yield_pct=bench_y,
        credit_spread_bps=spread_bps,
        days_since_last_trade=days_trade,
        bid_ask_spread_bps=45.0,
        issuer_leverage=3.1,
        trade_count_30d=2 if days_trade > 20 else 8,
        quote_age_days=quote_age,
    )
    pred = engine.predict([obs])[0]
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Fair Value (ML)", f"{pred.point_estimate:.2f}", f"Baseline: {pred.baseline_estimate:.2f}")
    p2.metric("80% Prediction Interval", f"[{pred.intervals['80%'].lower:.2f}, {pred.intervals['80%'].upper:.2f}]")
    p3.metric("90% Prediction Interval", f"[{pred.intervals['90%'].lower:.2f}, {pred.intervals['90%'].upper:.2f}]")
    p4.metric("95% Prediction Interval", f"[{pred.intervals['95%'].lower:.2f}, {pred.intervals['95%'].upper:.2f}]")

    if pred.human_review_recommended:
        st.error(f"HUMAN REVIEW RECOMMENDED: {', '.join(pred.review_reasons)}")
    else:
        st.success("Within calibrated in-distribution operating region.")

    col_f, col_c = st.columns(2)
    with col_f:
        st.markdown("**Top Feature Contributions (vs Training Medians)**")
        fdf = pd.DataFrame([{"Feature": k, "Contribution": v} for k, v in pred.feature_contributions.items()])
        st.plotly_chart(px.bar(fdf, x="Contribution", y="Feature", orientation="h"), use_container_width=True)
    with col_c:
        st.markdown("**Comparable Training Instruments**")
        st.dataframe(pd.DataFrame([c.model_dump() for c in pred.comparables]), use_container_width=True, hide_index=True)

with tab_cal:
    st.subheader("Calibration Curve & Actual vs Predicted")
    cal_rows = [{"Nominal (%)": v["nominal_coverage"] * 100, "Empirical In-Dist (%)": v["empirical_coverage"] * 100, "Empirical All Test (%)": ml_m["intervals"][k]["empirical_coverage"] * 100, "Mean Width": v["mean_interval_width"], "Interval Score": v["interval_score"]} for k, v in norm_m["intervals"].items()]
    cal_df = pd.DataFrame(cal_rows)
    st.dataframe(cal_df, use_container_width=True, hide_index=True)

    eval_df = pd.DataFrame(
        [
            {"instrument_id": o.instrument_id, "observed": o.observed_price, "predicted": p.point_estimate, "residual": (o.observed_price or 0.0) - p.point_estimate, "is_ood": p.is_ood}
            for o, p in zip(test_obs, test_preds)
        ]
    )
    c_a, c_b = st.columns(2)
    with c_a:
        fig_avp = px.scatter(eval_df, x="observed", y="predicted", color="is_ood", title="Actual vs Predicted Fair Value")
        fig_avp.add_trace(go.Scatter(x=[40, 140], y=[40, 140], mode="lines", name="Ideal y=x", line=dict(dash="dash")))
        st.plotly_chart(fig_avp, use_container_width=True)
    with c_b:
        st.plotly_chart(px.histogram(eval_df, x="residual", color="is_ood", nbins=30, title="Residual Error Distribution"), use_container_width=True)

    st.download_button("Download Valuation Report (JSON)", data=json.dumps(mdata, indent=2), file_name="valusense_report.json", mime="application/json")

with tab_shock:
    st.subheader("Model Comparison & Market-Shock Sensitivity")
    st.json({"baseline": base_m, "ml_all_test": ml_m, "ml_in_dist": norm_m})
    bench_csv = reports_dir / "benchmark_results.csv"
    if bench_csv.exists():
        st.dataframe(pd.read_csv(bench_csv), use_container_width=True, hide_index=True)
