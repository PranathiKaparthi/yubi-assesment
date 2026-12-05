"""Strict input validation, file security, and dataset quality checks."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from pydantic import ValidationError

from src.domain.models import CallMetadata, CallRecord, SpeakerRole, Utterance


@dataclass
class ValidationOutcome:
    valid: bool
    record: CallRecord | None = None
    error_code: str | None = None
    error_message: str | None = None
    content_hash: str = ""


@dataclass
class DataQualityReport:
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    duplicate_call_ids: int = 0
    empty_transcripts: int = 0
    invalid_speaker_roles: int = 0
    invalid_timestamps: int = 0
    malformed_records: int = 0
    nan_or_inf_metadata: int = 0
    issues: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        completeness = (
            (self.valid_records / self.total_records * 100.0) if self.total_records > 0 else 0.0
        )
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "duplicate_call_ids": self.duplicate_call_ids,
            "empty_transcripts": self.empty_transcripts,
            "invalid_speaker_roles": self.invalid_speaker_roles,
            "invalid_timestamps": self.invalid_timestamps,
            "malformed_records": self.malformed_records,
            "nan_or_inf_metadata": self.nan_or_inf_metadata,
            "data_completeness_pct": round(completeness, 4),
            "sample_issues": self.issues[:50],
        }


def safe_resolve_path(base_dir: Path, target_path: Path | str) -> Path:
    """Prevent path traversal outside an allowed base directory."""
    resolved_base = base_dir.resolve()
    resolved_target = (resolved_base / target_path).resolve() if not Path(target_path).is_absolute() else Path(target_path).resolve()
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise PermissionError(f"Path traversal blocked: {target_path}") from exc
    return resolved_target


def compute_call_content_hash(raw_payload: dict[str, Any]) -> str:
    canonical = json.dumps(raw_payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_call_payload(
    raw: Any,
    max_utterances: int = 2_000,
    max_chars: int = 500_000,
) -> ValidationOutcome:
    """Validate a single raw call dictionary into a typed CallRecord."""
    if not isinstance(raw, dict):
        return ValidationOutcome(
            valid=False,
            error_code="MALFORMED_RECORD",
            error_message="Call record must be a JSON object.",
        )

    call_id = raw.get("call_id")
    if not isinstance(call_id, str) or not call_id.strip():
        return ValidationOutcome(
            valid=False,
            error_code="INVALID_CALL_ID",
            error_message="Missing or empty call_id.",
        )
    call_id = call_id.strip()
    if any(ch in call_id for ch in ("/", "\\", "..", "\x00")):
        return ValidationOutcome(
            valid=False,
            error_code="INVALID_CALL_ID",
            error_message="Unsafe characters in call_id.",
        )

    raw_utterances = raw.get("utterances")
    if not isinstance(raw_utterances, list) or len(raw_utterances) == 0:
        return ValidationOutcome(
            valid=False,
            error_code="EMPTY_TRANSCRIPT",
            error_message="Transcript must contain at least one utterance.",
        )
    if len(raw_utterances) > max_utterances:
        return ValidationOutcome(
            valid=False,
            error_code="TRANSCRIPT_TOO_LARGE",
            error_message=f"Utterance count {len(raw_utterances)} exceeds limit {max_utterances}.",
        )

    parsed_utterances: list[Utterance] = []
    total_chars = 0
    prev_ts = -1.0
    for idx, item in enumerate(raw_utterances):
        if not isinstance(item, dict):
            return ValidationOutcome(
                valid=False,
                error_code="MALFORMED_UTTERANCE",
                error_message=f"Utterance {idx} is not an object.",
            )
        speaker_raw = item.get("speaker")
        if not isinstance(speaker_raw, str):
            return ValidationOutcome(
                valid=False,
                error_code="INVALID_SPEAKER_ROLE",
                error_message=f"Utterance {idx} speaker must be a string.",
            )
        try:
            speaker = SpeakerRole(speaker_raw.strip().upper())
        except ValueError:
            return ValidationOutcome(
                valid=False,
                error_code="INVALID_SPEAKER_ROLE",
                error_message=f"Unsupported speaker role '{speaker_raw}' at turn {idx}.",
            )

        ts = item.get("timestamp_sec", float(idx * 3))
        if not isinstance(ts, (int, float)) or isinstance(ts, bool) or not math.isfinite(float(ts)) or float(ts) < 0.0:
            return ValidationOutcome(
                valid=False,
                error_code="INVALID_TIMESTAMP",
                error_message=f"Invalid non-finite or negative timestamp at turn {idx}.",
            )
        ts_float = float(ts)
        if ts_float < prev_ts:
            return ValidationOutcome(
                valid=False,
                error_code="NON_MONOTONIC_TIMESTAMP",
                error_message=f"Timestamp {ts_float} precedes prior turn {prev_ts} at turn {idx}.",
            )
        prev_ts = ts_float

        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            return ValidationOutcome(
                valid=False,
                error_code="EMPTY_UTTERANCE",
                error_message=f"Empty utterance text at turn {idx}.",
            )
        total_chars += len(text)
        if total_chars > max_chars:
            return ValidationOutcome(
                valid=False,
                error_code="TRANSCRIPT_TOO_LARGE",
                error_message=f"Transcript character count exceeds {max_chars}.",
            )

        turn_index = item.get("turn_index", idx)
        if not isinstance(turn_index, int) or isinstance(turn_index, bool) or turn_index < 0:
            return ValidationOutcome(
                valid=False,
                error_code="INVALID_TURN_INDEX",
                error_message=f"Invalid turn_index at turn {idx}.",
            )

        try:
            parsed_utterances.append(
                Utterance(
                    turn_index=turn_index,
                    speaker=speaker,
                    timestamp_sec=ts_float,
                    text=text,
                )
            )
        except ValidationError as exc:
            return ValidationOutcome(
                valid=False,
                error_code="MALFORMED_UTTERANCE",
                error_message=str(exc),
            )

    raw_meta = raw.get("metadata") or {}
    if not isinstance(raw_meta, dict):
        return ValidationOutcome(
            valid=False,
            error_code="INVALID_METADATA",
            error_message="metadata must be a JSON object.",
        )

    for num_key in ("audio_duration_sec", "asr_confidence"):
        val = raw_meta.get(num_key)
        if val is not None:
            if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
                return ValidationOutcome(
                    valid=False,
                    error_code="INVALID_NUMERIC_METADATA",
                    error_message=f"Metadata field '{num_key}' is NaN, Inf, or non-numeric.",
                )

    try:
        metadata = CallMetadata(**raw_meta)
        record = CallRecord(call_id=call_id, utterances=parsed_utterances, metadata=metadata)
    except ValidationError as exc:
        return ValidationOutcome(
            valid=False,
            error_code="SCHEMA_VALIDATION_ERROR",
            error_message=str(exc),
        )

    return ValidationOutcome(
        valid=True,
        record=record,
        content_hash=compute_call_content_hash(raw),
    )


def parse_csv_calls(csv_text: str, max_bytes: int = 10 * 1024 * 1024) -> list[dict[str, Any]]:
    """Group CSV rows (call_id, turn_index, speaker, timestamp_sec, text, ...) into raw call dicts."""
    if len(csv_text.encode("utf-8")) > max_bytes:
        raise ValueError(f"CSV payload exceeds max allowed size ({max_bytes} bytes).")

    reader = csv.DictReader(io.StringIO(csv_text))
    required_cols = {"call_id", "speaker", "text"}
    if reader.fieldnames is None or not required_cols.issubset(set(reader.fieldnames)):
        raise ValueError(f"CSV missing required columns: {sorted(required_cols)}")

    grouped: dict[str, dict[str, Any]] = {}
    for row_idx, row in enumerate(reader):
        cid = (row.get("call_id") or "").strip() or f"__MISSING_ID_{row_idx}"
        entry = grouped.setdefault(
            cid,
            {
                "call_id": (row.get("call_id") or "").strip(),
                "utterances": [],
                "metadata": {
                    "call_type": row.get("call_type") or "loan_servicing",
                    "language": row.get("language") or "en",
                },
            },
        )
        turn_raw = row.get("turn_index")
        ts_raw = row.get("timestamp_sec")
        turn_idx: Any = len(entry["utterances"])
        if turn_raw is not None and turn_raw != "":
            try:
                turn_idx = int(turn_raw)
            except ValueError:
                turn_idx = turn_raw
        ts_val: Any = float(len(entry["utterances"]) * 3)
        if ts_raw is not None and ts_raw != "":
            try:
                ts_val = float(ts_raw)
            except ValueError:
                ts_val = ts_raw
        entry["utterances"].append(
            {
                "turn_index": turn_idx,
                "speaker": row.get("speaker"),
                "timestamp_sec": ts_val,
                "text": row.get("text"),
            }
        )
    return list(grouped.values())


def parse_json_or_jsonl_stream(text: str, max_bytes: int = 10 * 1024 * 1024) -> Iterator[Any]:
    """Stream JSON array or JSONL payloads safely within memory/size bounds."""
    if len(text.encode("utf-8")) > max_bytes:
        raise ValueError(f"Payload exceeds max allowed size ({max_bytes} bytes).")
    stripped = text.lstrip()
    if stripped.startswith("["):
        data = json.loads(stripped)
        if not isinstance(data, list):
            raise ValueError("Expected JSON array of call records.")
        for item in data:
            yield item
    elif stripped.startswith("{") and "\n" not in stripped.strip():
        yield json.loads(stripped)
    else:
        for line_no, line in enumerate(text.splitlines(), start=1):
            line_s = line.strip()
            if not line_s:
                continue
            try:
                yield json.loads(line_s)
            except json.JSONDecodeError as exc:
                yield {"__malformed_line__": line_no, "__error__": str(exc)}


def inspect_dataset_quality(raw_calls: list[Any]) -> DataQualityReport:
    """Inspect a dataset before running evaluation and report data quality anomalies."""
    report = DataQualityReport()
    seen_ids: set[str] = set()
    for idx, raw in enumerate(raw_calls):
        report.total_records += 1
        outcome = validate_call_payload(raw)
        if not outcome.valid:
            report.invalid_records += 1
            code = outcome.error_code or "UNKNOWN"
            if code in ("EMPTY_TRANSCRIPT", "EMPTY_UTTERANCE"):
                report.empty_transcripts += 1
            elif code == "INVALID_SPEAKER_ROLE":
                report.invalid_speaker_roles += 1
            elif code in ("INVALID_TIMESTAMP", "NON_MONOTONIC_TIMESTAMP"):
                report.invalid_timestamps += 1
            elif code == "INVALID_NUMERIC_METADATA":
                report.nan_or_inf_metadata += 1
            else:
                report.malformed_records += 1
            report.issues.append(
                {
                    "index": idx,
                    "call_id": raw.get("call_id") if isinstance(raw, dict) else None,
                    "error_code": code,
                    "error_message": outcome.error_message,
                }
            )
            continue

        if outcome.record is None:
            report.invalid_records += 1
            continue
        if outcome.record.call_id in seen_ids:
            report.duplicate_call_ids += 1
            report.issues.append(
                {
                    "index": idx,
                    "call_id": outcome.record.call_id,
                    "error_code": "DUPLICATE_CALL_ID",
                    "error_message": f"Duplicate call_id '{outcome.record.call_id}' in input batch.",
                }
            )
        else:
            seen_ids.add(outcome.record.call_id)
        report.valid_records += 1
    return report
