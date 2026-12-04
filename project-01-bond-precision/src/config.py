"""Immutable configuration and structured JSON logging for BondPrecision."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    env: str = "local"
    engine_version: str = "1.0.0"
    random_seed: int = 42
    ytm_tolerance: float = 1e-12
    ytm_max_iter: int = 200
    ytm_min_bound: float = -0.95
    ytm_max_bound: float = 5.0
    price_quantize: str = "0.00000001"
    invariant_tolerance: float = 1e-8
    max_upload_bytes: int = 20 * 1024 * 1024
    base_dir: Path = Path(__file__).resolve().parent.parent

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("BONDPRECISION_ENV", "local"),
            random_seed=int(os.getenv("BONDPRECISION_RANDOM_SEED", "42")),
            max_upload_bytes=int(os.getenv("BONDPRECISION_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024))),
        )


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            payload["data"] = extra
        return json.dumps(payload, default=str)


def get_logger(name: str = "bondprecision", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger
