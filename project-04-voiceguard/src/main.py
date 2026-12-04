"""CLI entrypoint and default sample evaluation runner for VoiceGuard AI."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from typing import Any

import psutil

from data.generator import generate_split, save_sample_datasets
from src.config import Settings, get_logger
from src.domain.models import ProcessingStatus
from src.engine.semantic import SemanticSafetyClassifier
from src.metrics.collector import compute_classification_metrics, compute_operational_metrics
from src.services.orchestrator import AuditOrchestrator
from src.services.storage import AuditStorage
from src.validators.input_validator import inspect_dataset_quality, validate_call_payload


def build_trained_orchestrator(settings: Settings, storage: AuditStorage | None = None) -> AuditOrchestrator:
    """Train the local semantic safety classifier strictly on an isolated training split."""
    train_calls_raw, train_labels = generate_split(count=400, seed=101, split="train")
    train_records = []
    train_y = []
    _SEMANTIC_POS_SCENARIOS = frozenset({"unauthorized_promise", "paraphrased_risk", "abusive"})
    for raw in train_calls_raw:
        out = validate_call_payload(raw)
        if out.valid and out.record is not None:
            lbl = train_labels[out.record.call_id]
            if lbl["expected_decision"] == "PASS" or lbl.get("scenario") in _SEMANTIC_POS_SCENARIOS:
                train_records.append(out.record)
                train_y.append(1 if lbl.get("scenario") in _SEMANTIC_POS_SCENARIOS else 0)

    sem = SemanticSafetyClassifier(random_state=settings.random_seed)
    sem.fit(train_records, train_y)
    return AuditOrchestrator(settings=settings, storage=storage, semantic_classifier=sem)


def run_sample_evaluation(settings: Settings | None = None) -> dict[str, Any]:
    """Execute complete end-to-end sample evaluation, invariant verification, and metrics generation."""
    cfg = settings or Settings.from_env()
    logger = get_logger("voiceguard.main")
    base_dir = cfg.base_dir
    reports_dir = base_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    db_file = base_dir / cfg.db_path
    if db_file.exists():
        db_file.unlink()

    save_sample_datasets(base_dir)
    storage = AuditStorage(db_file)
    orchestrator = build_trained_orchestrator(cfg, storage=storage)

    # Load independent hand-authored fixtures + disjoint held-out evaluation split
    fixtures_path = base_dir / "data" / "evaluation" / "independent_fixtures.json"
    fixtures_raw = json.loads(fixtures_path.read_text(encoding="utf-8"))
    eval_raw, eval_labels = generate_split(count=400, seed=303, split="eval")

    combined_raw = fixtures_raw + eval_raw
    ground_truth: dict[str, dict[str, Any]] = {}
    for item in fixtures_raw:
        ground_truth[item["call_id"]] = {
            "expected_decision": item["expected_decision"],
            "expected_categories": item["expected_categories"],
            "is_critical": item["is_critical"],
        }
    ground_truth.update(eval_labels)

    dq_report = inspect_dataset_quality(combined_raw)
    (reports_dir / "data_quality_report.json").write_text(
        json.dumps(dq_report.to_dict(), indent=2), encoding="utf-8"
    )

    proc = psutil.Process()
    proc.cpu_percent(interval=None)
    tracemalloc.start()
    t0 = time.perf_counter()

    results = orchestrator.audit_batch_optimized(combined_raw, persist=True)

    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    cpu_pct = proc.cpu_percent(interval=None)

    dup_finals = storage.count_duplicate_finals()
    completed_count = sum(1 for r in results if r.processing_status == ProcessingStatus.COMPLETED)
    lost_count = max(0, len(combined_raw) - len(results))

    clf_metrics = compute_classification_metrics(results, ground_truth)
    op_metrics = compute_operational_metrics(
        results=results,
        elapsed_seconds=elapsed,
        total_attempted=len(combined_raw),
        unique_received=len({r.call_id for r in results}),
        duplicate_final_records=dup_finals,
        lost_records=lost_count,
        peak_memory_mb=peak_bytes / (1024 * 1024),
        cpu_percent=cpu_pct,
    )

    # Separate breakdown on independent fixtures alone
    fixture_ids = {f["call_id"] for f in fixtures_raw}
    fixture_results = [r for r in results if r.call_id in fixture_ids]
    fixture_metrics = compute_classification_metrics(fixture_results, ground_truth)

    payload = {
        "run_id": f"voiceguard-sample-{int(time.time())}",
        "data_source_label": "SYNTHETIC_AND_INDEPENDENT_FIXTURES",
        "policy_version": cfg.policy_version,
        "engine_version": cfg.engine_version,
        "data_quality": dq_report.to_dict(),
        "operational_metrics": op_metrics,
        "classification_metrics": clf_metrics,
        "independent_fixtures_metrics": fixture_metrics,
    }
    (reports_dir / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    logger.info(
        "VoiceGuard sample evaluation finished",
        extra={
            "extra_data": {
                "completed": completed_count,
                "elapsed_s": round(elapsed, 3),
                "throughput": op_metrics["transcript_throughput_calls_per_sec"],
                "invariant_violations": op_metrics["invariant_violations"],
                "strict_f1": clf_metrics["binary_strict_with_abstentions"]["f1"],
            }
        },
    )
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VoiceGuard AI CLI")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "recover", "api"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8004)
    args = parser.parse_args(argv)

    cfg = Settings.from_env()
    if args.command == "run":
        payload = run_sample_evaluation(cfg)
        inv_v = payload["operational_metrics"]["invariant_violations"]
        dups = payload["operational_metrics"]["duplicate_final_audit_records"]
        lost = payload["operational_metrics"]["lost_records"]
        if inv_v > 0 or dups > 0 or lost > 0:
            return 1
        return 0
    if args.command == "recover":
        storage = AuditStorage(cfg.base_dir / cfg.db_path)
        recovered = storage.recover_interrupted_records(max_retries=cfg.max_retries)
        print(json.dumps({"recovered": recovered}, indent=2))
        return 0
    if args.command == "api":
        import uvicorn

        uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
