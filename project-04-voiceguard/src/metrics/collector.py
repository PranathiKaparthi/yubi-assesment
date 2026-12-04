"""Comprehensive classification, calibration, and operational metrics engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.domain.models import AuditResult, Decision, ProcessingStatus, ViolationCategory


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    business_meaning: str
    formula: str
    unit: str
    limitations: str


METRIC_DEFINITIONS: dict[str, MetricDefinition] = {
    "precision": MetricDefinition(
        name="Precision",
        business_meaning="Share of flagged violations that are true violations.",
        formula="TP / (TP + FP)",
        unit="ratio [0,1]",
        limitations="Undefined when TP + FP == 0 (reported as N/A).",
    ),
    "recall": MetricDefinition(
        name="Recall",
        business_meaning="Share of actual violations caught by VoiceGuard.",
        formula="TP / (TP + FN)",
        unit="ratio [0,1]",
        limitations="Undefined when TP + FN == 0 (reported as N/A).",
    ),
    "f1": MetricDefinition(
        name="F1 Score",
        business_meaning="Harmonic mean of Precision and Recall.",
        formula="2 * Precision * Recall / (Precision + Recall)",
        unit="ratio [0,1]",
        limitations="Undefined when Precision + Recall == 0.",
    ),
    "throughput": MetricDefinition(
        name="Transcript Auditing Throughput",
        business_meaning="Audited call transcripts processed per second (excludes ASR audio decoding).",
        formula="Completed Calls / Elapsed Seconds",
        unit="calls/sec",
        limitations="Transcript-only throughput; does not measure audio-to-text ASR latency.",
    ),
}


def _safe_div(num: float, den: float) -> float | None:
    if den == 0:
        return None
    return round(num / den, 6)


def compute_classification_metrics(
    results: list[AuditResult],
    ground_truth: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute multi-class, binary (with & without REVIEW abstentions), per-policy, and critical recall metrics."""
    classes = [Decision.PASS.value, Decision.REVIEW.value, Decision.VIOLATION.value]
    cm: dict[str, dict[str, int]] = {t: {p: 0 for p in classes} for t in classes}

    # Binary metrics: Violation (positive) vs Safe (negative)
    # 1) Strict evaluation (including abstentions: REVIEW on VIOLATION counts as FN; REVIEW on PASS counts as FP/abstention)
    tp_strict = fp_strict = tn_strict = fn_strict = 0
    # 2) Non-abstention evaluation (evaluating only calls where model returned PASS or VIOLATION)
    tp_decided = fp_decided = tn_decided = fn_decided = 0
    abstention_count = 0

    crit_total = crit_caught = 0
    per_policy_counts: dict[str, dict[str, int]] = {
        cat.value: {"tp": 0, "fp": 0, "fn": 0} for cat in ViolationCategory
    }

    evaluated = 0
    for res in results:
        gt = ground_truth.get(res.call_id)
        if gt is None or res.processing_status != ProcessingStatus.COMPLETED or res.decision is None:
            continue
        evaluated += 1
        true_dec = gt["expected_decision"]
        pred_dec = res.decision.value
        if true_dec in cm and pred_dec in cm[true_dec]:
            cm[true_dec][pred_dec] += 1

        # Binary mapping: VIOLATION is positive (1), PASS is negative (0)
        if true_dec == Decision.VIOLATION.value:
            if pred_dec == Decision.VIOLATION.value:
                tp_strict += 1
                tp_decided += 1
            elif pred_dec == Decision.REVIEW.value:
                abstention_count += 1
                fn_strict += 1  # REVIEW is NOT counted as catching or passing
            else:
                fn_strict += 1
                fn_decided += 1
        elif true_dec == Decision.PASS.value:
            if pred_dec == Decision.PASS.value:
                tn_strict += 1
                tn_decided += 1
            elif pred_dec == Decision.REVIEW.value:
                abstention_count += 1
                fp_strict += 1  # Escalated safe call consumes human review
            else:
                fp_strict += 1
                fp_decided += 1
        else:
            # Ground-truth REVIEW/borderline call
            if pred_dec == Decision.REVIEW.value:
                abstention_count += 1

        if gt.get("is_critical", False):
            crit_total += 1
            if pred_dec in (Decision.VIOLATION.value, Decision.REVIEW.value) and pred_dec == Decision.VIOLATION.value:
                crit_caught += 1

        true_cats = set(gt.get("expected_categories", []))
        pred_cats = {c.value for c in res.violation_categories}
        for cat_name, counts in per_policy_counts.items():
            in_true = cat_name in true_cats
            in_pred = cat_name in pred_cats
            if in_true and in_pred:
                counts["tp"] += 1
            elif not in_true and in_pred:
                counts["fp"] += 1
            elif in_true and not in_pred:
                counts["fn"] += 1

    def _binary_summary(tp: int, fp: int, tn: int, fn: int) -> dict[str, Any]:
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1 = (
            _safe_div(2 * prec * rec, prec + rec)
            if prec is not None and rec is not None and (prec + rec) > 0
            else None
        )
        acc = _safe_div(tp + tn, tp + fp + tn + fn)
        fpr = _safe_div(fp, fp + tn)
        fnr = _safe_div(fn, fn + tp)
        return {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "accuracy": acc,
            "fpr": fpr,
            "fnr": fnr,
        }

    # Multi-class Macro & Micro P/R/F1 over PASS / REVIEW / VIOLATION
    per_class: dict[str, dict[str, Any]] = {}
    macro_ps: list[float] = []
    macro_rs: list[float] = []
    macro_f1s: list[float] = []
    supports: dict[str, int] = {}
    total_tp = total_fp = total_fn = 0

    for cls in classes:
        tp_c = cm[cls][cls]
        fp_c = sum(cm[t][cls] for t in classes if t != cls)
        fn_c = sum(cm[cls][p] for p in classes if p != cls)
        sup_c = sum(cm[cls].values())
        supports[cls] = sup_c
        total_tp += tp_c
        total_fp += fp_c
        total_fn += fn_c
        p_c = _safe_div(tp_c, tp_c + fp_c)
        r_c = _safe_div(tp_c, tp_c + fn_c)
        f1_c = (
            _safe_div(2 * p_c * r_c, p_c + r_c)
            if p_c is not None and r_c is not None and (p_c + r_c) > 0
            else None
        )
        per_class[cls] = {"precision": p_c, "recall": r_c, "f1": f1_c, "support": sup_c}
        if sup_c > 0:
            macro_ps.append(p_c if p_c is not None else 0.0)
            macro_rs.append(r_c if r_c is not None else 0.0)
            macro_f1s.append(f1_c if f1_c is not None else 0.0)

    total_sup = sum(supports.values())
    weighted_f1 = (
        round(
            sum(
                (per_class[c]["f1"] or 0.0) * supports[c]
                for c in classes
            )
            / total_sup,
            6,
        )
        if total_sup > 0
        else None
    )
    micro_p = _safe_div(total_tp, total_tp + total_fp)
    micro_r = _safe_div(total_tp, total_tp + total_fn)
    micro_f1 = (
        _safe_div(2 * micro_p * micro_r, micro_p + micro_r)
        if micro_p is not None and micro_r is not None and (micro_p + micro_r) > 0
        else None
    )

    per_policy: dict[str, dict[str, Any]] = {}
    for cat_name, cnt in per_policy_counts.items():
        if cnt["tp"] + cnt["fp"] + cnt["fn"] == 0:
            continue
        p_val = _safe_div(cnt["tp"], cnt["tp"] + cnt["fp"])
        r_val = _safe_div(cnt["tp"], cnt["tp"] + cnt["fn"])
        per_policy[cat_name] = {
            "tp": cnt["tp"],
            "fp": cnt["fp"],
            "fn": cnt["fn"],
            "precision": p_val,
            "recall": r_val,
        }

    return {
        "evaluated_calls": evaluated,
        "abstention_review_count": abstention_count,
        "confusion_matrix": cm,
        "binary_strict_with_abstentions": _binary_summary(tp_strict, fp_strict, tn_strict, fn_strict),
        "binary_decided_without_abstentions": _binary_summary(tp_decided, fp_decided, tn_decided, fn_decided),
        "multiclass_per_class": per_class,
        "macro_precision": round(float(np.mean(macro_ps)), 6) if macro_ps else None,
        "macro_recall": round(float(np.mean(macro_rs)), 6) if macro_rs else None,
        "macro_f1": round(float(np.mean(macro_f1s)), 6) if macro_f1s else None,
        "micro_precision": micro_p,
        "micro_recall": micro_r,
        "micro_f1": micro_f1,
        "weighted_f1": weighted_f1,
        "critical_violation_recall": _safe_div(crit_caught, crit_total),
        "critical_violations_total": crit_total,
        "critical_violations_caught": crit_caught,
        "per_policy_metrics": per_policy,
    }


def compute_operational_metrics(
    results: list[AuditResult],
    elapsed_seconds: float,
    total_attempted: int,
    unique_received: int,
    duplicate_final_records: int = 0,
    lost_records: int = 0,
    peak_memory_mb: float = 0.0,
    cpu_percent: float = 0.0,
    total_llm_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Compute throughput, latency percentiles, completeness, and resource metrics."""
    latencies = [r.latency_ms for r in results if r.processing_status == ProcessingStatus.COMPLETED]
    completed = sum(1 for r in results if r.processing_status == ProcessingStatus.COMPLETED)
    invalid = sum(1 for r in results if r.processing_status == ProcessingStatus.INVALID)
    failed = sum(1 for r in results if r.processing_status == ProcessingStatus.FAILED)
    pending = sum(
        1
        for r in results
        if r.processing_status in (
            ProcessingStatus.RECEIVED,
            ProcessingStatus.VALIDATED,
            ProcessingStatus.AUDITING,
            ProcessingStatus.RETRYING,
        )
    )
    pass_cnt = sum(1 for r in results if r.decision == Decision.PASS)
    viol_cnt = sum(1 for r in results if r.decision == Decision.VIOLATION)
    rev_cnt = sum(1 for r in results if r.decision == Decision.REVIEW)
    retries = sum(r.retry_count for r in results)
    inv_violations = sum(
        1
        for r in results
        for ic in r.invariant_checks
        if not ic.passed
    )

    lat_arr = np.asarray(latencies, dtype=np.float64) if latencies else np.asarray([], dtype=np.float64)
    p50 = round(float(np.percentile(lat_arr, 50)), 4) if lat_arr.size > 0 else None
    p95 = round(float(np.percentile(lat_arr, 95)), 4) if lat_arr.size > 0 else None
    p99 = round(float(np.percentile(lat_arr, 99)), 4) if lat_arr.size > 0 else None

    safe_elapsed = max(elapsed_seconds, 1e-9)
    throughput = round(len(results) / safe_elapsed, 2)
    successful_throughput = round(completed / safe_elapsed, 2)
    est_daily_24h = int(math.floor(successful_throughput * 86400))
    est_daily_8h = int(math.floor(successful_throughput * 28800))

    return {
        "total_calls_received": total_attempted,
        "unique_calls_received": unique_received,
        "successfully_audited_calls": completed,
        "invalid_calls": invalid,
        "failed_calls": failed,
        "pending_calls": pending,
        "safe_pass_calls": pass_cnt,
        "violating_calls": viol_cnt,
        "human_review_calls": rev_cnt,
        "audit_completeness_pct": round((completed + invalid + failed) / total_attempted * 100.0, 4) if total_attempted else None,
        "error_rate_pct": round((failed + invalid) / total_attempted * 100.0, 4) if total_attempted else None,
        "success_rate_pct": round(completed / total_attempted * 100.0, 4) if total_attempted else None,
        "human_review_rate_pct": round(rev_cnt / completed * 100.0, 4) if completed else None,
        "retry_rate_pct": round(retries / total_attempted * 100.0, 4) if total_attempted else None,
        "duplicate_final_audit_records": duplicate_final_records,
        "lost_records": lost_records,
        "invariant_violations": inv_violations,
        "elapsed_seconds": round(elapsed_seconds, 4),
        "transcript_throughput_calls_per_sec": throughput,
        "successful_transcript_throughput_calls_per_sec": successful_throughput,
        "estimated_24h_transcript_capacity": est_daily_24h,
        "estimated_8h_transcript_capacity": est_daily_8h,
        "capacity_note": "Estimated from transcript-auditing throughput only; excludes audio ASR.",
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "latency_p99_ms": p99,
        "latency_min_ms": round(float(np.min(lat_arr)), 4) if lat_arr.size > 0 else None,
        "latency_max_ms": round(float(np.max(lat_arr)), 4) if lat_arr.size > 0 else None,
        "latency_mean_ms": round(float(np.mean(lat_arr)), 4) if lat_arr.size > 0 else None,
        "latency_std_ms": round(float(np.std(lat_arr)), 4) if lat_arr.size > 0 else None,
        "cpu_utilization_pct": round(cpu_percent, 2),
        "peak_memory_mb": round(peak_memory_mb, 2),
        "cost_per_1000_calls_usd": round((total_llm_cost_usd / max(completed, 1)) * 1000.0, 4),
    }
