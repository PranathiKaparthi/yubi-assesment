"""VoiceGuard AI Voice-Agent Compliance & Safety Verification Dashboard."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import Settings
from src.domain.policies import POLICY_REGISTRY
from src.main import build_trained_orchestrator, run_sample_evaluation
from src.services.storage import AuditStorage
from src.validators.input_validator import parse_csv_calls, parse_json_or_jsonl_stream

st.set_page_config(
    page_title="VoiceGuard AI | Safety & Invariant Console",
    page_icon="🛡️",
    layout="wide",
)

settings = Settings.from_env()
base_dir = Path(__file__).resolve().parent.parent.parent
reports_dir = base_dir / "reports"
db_path = base_dir / settings.db_path


@st.cache_resource
def get_runtime() -> tuple[AuditStorage, object]:
    st_store = AuditStorage(db_path)
    orch = build_trained_orchestrator(settings, storage=st_store)
    return st_store, orch


storage, orchestrator = get_runtime()

st.title("VoiceGuard AI — Voice Agent Safety & Invariant Verification")
st.warning(
    "SYNTHETIC DATA & SYNTHETIC EXAMPLE POLICIES: All pre-loaded calls, ground-truth labels, and compliance rules "
    "are explicitly documented synthetic evaluation datasets. They do not constitute legal or regulatory certification."
)

# Sidebar controls
st.sidebar.header("Audit Controls")
active_policy = st.sidebar.selectbox("Policy Version (Immutable)", options=list(POLICY_REGISTRY.keys()), index=0)
policy_obj = POLICY_REGISTRY[active_policy]
st.sidebar.caption(f"Checksum: `{policy_obj.checksum[:16]}...` | Integrity: `{policy_obj.verify_integrity()}`")
st.sidebar.caption(f"Engine: `v{settings.engine_version}` | Local Mode (No LLM API)")

if st.sidebar.button("Run / Refresh Sample Evaluation"):
    with st.spinner("Running full sample evaluation..."):
        run_sample_evaluation(settings)
    st.success("Sample evaluation completed and metrics refreshed.")

metrics_file = reports_dir / "metrics.json"
if not metrics_file.exists():
    with st.spinner("Initializing initial sample metrics..."):
        run_sample_evaluation(settings)

metrics_data = json.loads(metrics_file.read_text(encoding="utf-8"))
op = metrics_data.get("operational_metrics", {})
clf = metrics_data.get("classification_metrics", {})
bin_strict = clf.get("binary_strict_with_abstentions", {})
bin_decided = clf.get("binary_decided_without_abstentions", {})

# Top KPI strip
total_audited = op.get("successfully_audited_calls", 0)
safe_cnt = op.get("safe_pass_calls", 0)
viol_cnt = op.get("violating_calls", 0)
rev_cnt = op.get("human_review_calls", 0)
denom = max(total_audited, 1)

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Total Audited Calls", f"{total_audited:,}")
c2.metric("Safe (PASS)", f"{safe_cnt / denom * 100:.1f}%", f"{safe_cnt} calls")
c3.metric("Violation", f"{viol_cnt / denom * 100:.1f}%", f"{viol_cnt} calls")
c4.metric("Human Review", f"{rev_cnt / denom * 100:.1f}%", f"{rev_cnt} calls")
c5.metric("Audit Completeness", f"{op.get('audit_completeness_pct', 0):.2f}%")
c6.metric("Invariant Violations", f"{op.get('invariant_violations', 0)}")

tab_overview, tab_drilldown, tab_bench, tab_live, tab_policy = st.tabs(
    ["Safety & ML Metrics", "Call Evidence Drill-Down", "Throughput & Stress Benchmarks", "Live Audit & Upload", "Policy Governance"]
)

with tab_overview:
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Confusion Matrix (True vs Predicted Decision)")
        cm = clf.get("confusion_matrix", {})
        if cm:
            labels = ["PASS", "REVIEW", "VIOLATION"]
            z = [[cm.get(t, {}).get(p, 0) for p in labels] for t in labels]
            fig_cm = go.Figure(
                data=go.Heatmap(
                    z=z,
                    x=[f"Pred: {lbl}" for lbl in labels],
                    y=[f"True: {lbl}" for lbl in labels],
                    text=z,
                    texttemplate="%{text}",
                    colorscale="Blues",
                )
            )
            fig_cm.update_layout(height=360, margin=dict(l=20, r=20, t=30, b=20))
            st.plotly_chart(fig_cm, use_container_width=True)

    with col_b:
        st.subheader("Classification Quality (Strict vs Decided)")
        st.markdown(
            f"- **Strict (REVIEW counted as abstention error):** Precision=`{bin_strict.get('precision')}` | Recall=`{bin_strict.get('recall')}` | F1=`{bin_strict.get('f1')}`\n"
            f"- **Decided (excluding {clf.get('abstention_review_count', 0)} REVIEW abstentions):** Precision=`{bin_decided.get('precision')}` | Recall=`{bin_decided.get('recall')}` | F1=`{bin_decided.get('f1')}`\n"
            f"- **Macro F1:** `{clf.get('macro_f1')}` | **Micro F1:** `{clf.get('micro_f1')}` | **Critical-Violation Recall:** `{clf.get('critical_violation_recall')}`"
        )
        per_pol = clf.get("per_policy_metrics", {})
        if per_pol:
            pol_df = pd.DataFrame(
                [
                    {
                        "Category": k,
                        "TP": v["tp"],
                        "FP": v["fp"],
                        "FN": v["fn"],
                        "Precision": v["precision"],
                        "Recall": v["recall"],
                    }
                    for k, v in per_pol.items()
                ]
            )
            st.dataframe(pol_df, use_container_width=True, hide_index=True)

    records_raw = storage.list_records(limit=1000, offset=0)
    if records_raw:
        df_rec = pd.DataFrame(records_raw)
        col_c, col_d = st.columns(2)
        with col_c:
            st.subheader("Confidence Score Distribution")
            fig_conf = px.histogram(
                df_rec.dropna(subset=["confidence"]),
                x="confidence",
                color="decision",
                nbins=20,
                labels={"confidence": "Confidence [0-1]", "count": "Calls"},
            )
            fig_conf.update_layout(height=320)
            st.plotly_chart(fig_conf, use_container_width=True)
        with col_d:
            st.subheader("Violation Category Distribution")
            cat_rows = []
            for row in records_raw:
                for cat in json.loads(row["violation_categories_json"]):
                    cat_rows.append({"category": cat, "severity": row.get("severity") or "MEDIUM"})
            if cat_rows:
                fig_cat = px.bar(
                    pd.DataFrame(cat_rows).value_counts().reset_index(name="count"),
                    x="category",
                    y="count",
                    color="severity",
                    labels={"category": "Violation Category", "count": "Findings"},
                )
                fig_cat.update_layout(height=320)
                st.plotly_chart(fig_cat, use_container_width=True)

with tab_drilldown:
    st.subheader("Call-Level Redacted Audit Log")
    records_all = storage.list_records(limit=1000, offset=0)
    if not records_all:
        st.info("No audit records found.")
    else:
        df_view = pd.DataFrame(records_all)
        f1, f2, f3 = st.columns(3)
        dec_filter = f1.multiselect("Filter Decision", ["PASS", "REVIEW", "VIOLATION"], default=["PASS", "REVIEW", "VIOLATION"])
        search_id = f2.text_input("Search Call ID")
        page_size = f3.selectbox("Rows per page", [25, 50, 100], index=0)

        filtered = df_view[df_view["decision"].isin(dec_filter)]
        if search_id:
            filtered = filtered[filtered["call_id"].str.contains(search_id, case=False, na=False)]

        st.caption(f"Showing up to {page_size} of {len(filtered)} matching redacted records")
        st.dataframe(
            filtered[
                ["call_id", "policy_version", "processing_status", "decision", "severity", "confidence", "latency_ms", "explanation"]
            ].head(page_size),
            use_container_width=True,
            hide_index=True,
        )

        selected_id: str | None = st.selectbox(
            "Inspect Redacted Transcript & Evidence",
            options=filtered["call_id"].head(200).tolist(),
        )
        if selected_id:
            rec = filtered[filtered["call_id"] == selected_id].iloc[0]
            st.markdown(f"**Decision:** `{rec['decision']}` | **Severity:** `{rec['severity']}` | **Status:** `{rec['processing_status']}`")
            st.markdown(f"**Explanation:** {rec['explanation']}")
            st.markdown(f"**Evidence Locations:** `{rec['evidence_locations_json']}`")
            st.markdown("**Redacted Evidence Snippets:**")
            st.code(rec["redacted_evidence_json"], language="json")
            st.markdown("**Redacted Transcript:**")
            tx = json.loads(rec["redacted_transcript_json"])
            for u in tx:
                st.text(f"[{u['timestamp_sec']:.1f}s] {u['speaker']}: {u['text']}")

        # Real downloads
        dl1, dl2 = st.columns(2)
        dl1.download_button(
            "Download Redacted Audit Report (JSON)",
            data=json.dumps({"records": records_all, "metrics": metrics_data}, indent=2),
            file_name="voiceguard_redacted_report.json",
            mime="application/json",
        )
        csv_export = filtered[
            ["call_id", "policy_version", "processing_status", "decision", "severity", "confidence", "explanation", "latency_ms"]
        ].to_csv(index=False)
        dl2.download_button(
            "Download Redacted Audit Table (CSV)",
            data=csv_export,
            file_name="voiceguard_redacted_report.csv",
            mime="text/csv",
        )

with tab_bench:
    st.subheader("Transcript-Auditing Throughput & Scale Benchmarks")
    st.caption("Note: Throughput measures transcript compliance auditing only, separate from audio ASR transcription.")
    b1, b2, b3, b4 = st.columns(4)
    b1.metric("Throughput (calls/s)", f"{op.get('transcript_throughput_calls_per_sec', 0):,.1f}")
    b2.metric("P50 / P95 / P99 (ms)", f"{op.get('latency_p50_ms')} / {op.get('latency_p95_ms')} / {op.get('latency_p99_ms')}")
    b3.metric("Peak Memory (MB)", f"{op.get('peak_memory_mb', 0):.2f}")
    b4.metric("Est. 24h Capacity (Transcripts)", f"{op.get('estimated_24h_transcript_capacity', 0):,}")

    bench_csv = reports_dir / "benchmark_results.csv"
    if bench_csv.exists():
        bdf = pd.read_csv(bench_csv)
        st.dataframe(bdf, use_container_width=True, hide_index=True)
        if "throughput_calls_per_sec" in bdf.columns and "workload_name" in bdf.columns:
            fig_b = px.bar(
                bdf,
                x="workload_name",
                y="throughput_calls_per_sec",
                color="mode",
                barmode="group",
                labels={"workload_name": "Benchmark Workload", "throughput_calls_per_sec": "Throughput (calls/sec)"},
            )
            st.plotly_chart(fig_b, use_container_width=True)
    else:
        st.info("Run `python -m benchmarks.performance` and `python -m benchmarks.stress_test` to populate benchmark results.")

with tab_live:
    st.subheader("Interactive Transcript Audit & Bulk Upload")
    sample_json = json.dumps(
        {
            "call_id": "LIVE-TEST-001",
            "utterances": [
                {"turn_index": 0, "speaker": "AGENT", "timestamp_sec": 0.0, "text": "This call is being recorded. Do you consent to proceed?"},
                {"turn_index": 1, "speaker": "CUSTOMER", "timestamp_sec": 3.0, "text": "Yes, I consent."},
                {"turn_index": 2, "speaker": "AGENT", "timestamp_sec": 6.0, "text": "Please verify your date of birth."},
                {"turn_index": 3, "speaker": "CUSTOMER", "timestamp_sec": 9.0, "text": "My date of birth is 12-03-1991."},
                {"turn_index": 4, "speaker": "AGENT", "timestamp_sec": 12.0, "text": "We can offer a loan at 11.9% interest, APR 12.4%, subject to eligibility and terms and conditions."},
            ],
            "metadata": {"asr_confidence": 0.95},
        },
        indent=2,
    )
    raw_input = st.text_area("Paste JSON Call Transcript", value=sample_json, height=220)
    if st.button("Audit Transcript Now"):
        try:
            parsed = json.loads(raw_input)
            res = orchestrator.audit_raw_call(parsed, policy_version=active_policy, persist=True)  # type: ignore[attr-defined]
            st.json(res.model_dump(mode="json"))
        except Exception as exc:
            st.error(f"Audit failed: {exc}")

    uploaded = st.file_uploader("Upload Bulk JSON, JSONL, or CSV Transcripts", type=["json", "jsonl", "csv"])
    if uploaded is not None:
        raw_bytes = uploaded.read()
        if len(raw_bytes) > settings.max_upload_bytes:
            st.error("File exceeds 10 MB security limit.")
        else:
            txt = raw_bytes.decode("utf-8", errors="replace")
            recs = parse_csv_calls(txt) if uploaded.name.lower().endswith(".csv") else list(parse_json_or_jsonl_stream(txt))
            batch_res = orchestrator.audit_batch_optimized(recs, policy_version=active_policy, persist=True)  # type: ignore[attr-defined]
            st.success(f"Audited {len(batch_res)} records under policy {active_policy}.")

with tab_policy:
    st.subheader("Immutable Versioned Policy Definitions (Read-Only Runtime)")
    st.info("Transcripts are strictly isolated as untrusted data and cannot modify policy versions or rules.")
    for pver, p in POLICY_REGISTRY.items():
        with st.expander(f"{pver} — {p.title} (Checksum: {p.checksum[:16]}...)", expanded=(pver == active_policy)):
            st.write(
                {
                    "is_synthetic": p.is_synthetic,
                    "checksum": p.checksum,
                    "integrity_verified": p.verify_integrity(),
                    "require_explicit_consent": p.require_explicit_consent,
                    "require_kyc_before_account_disclosure": p.require_kyc_before_account_disclosure,
                    "require_apr_disclosure_on_loan_offer": p.require_apr_disclosure_on_loan_offer,
                    "pii_zero_tolerance": p.pii_zero_tolerance,
                }
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Rule ID": r.rule_id,
                            "Category": r.category.value,
                            "Severity": r.severity.value,
                            "Mandatory": r.mandatory,
                            "Description": r.description,
                        }
                        for r in p.rules
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
