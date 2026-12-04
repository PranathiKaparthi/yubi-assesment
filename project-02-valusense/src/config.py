"""Configuration and structured JSON logging for ValuSense AI."""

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
    model_version: str = "valusense-hgbr-conformal-v1"
    data_version: str = "synthetic-illiquid-v1"
    random_seed: int = 42
    stale_days_threshold: int = 14
    min_calibration_samples: int = 20
    ood_z_threshold: float = 3.2
    base_dir: Path = Path(__file__).resolve().parent.parent

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("VALUSENSE_ENV", "local"),
            random_seed=int(os.getenv("VALUSENSE_RANDOM_SEED", "42")),
            stale_days_threshold=int(os.getenv("VALUSENSE_STALE_DAYS_THRESHOLD", "14")),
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


def get_logger(name: str = "valusense", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger
