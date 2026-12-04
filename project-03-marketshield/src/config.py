"""Configuration and structured JSON logging for MarketShield."""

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
    sim_ticks: int = 2000
    tick_size: float = 0.05
    maker_fee_bps: float = 1.0
    taker_fee_bps: float = 3.0
    initial_cash: float = 100_000.0
    max_abs_inventory: int = 100
    max_order_size: int = 20
    max_loss_limit: float = 5_000.0
    stale_tick_threshold: int = 25
    annualization_ticks: int = 252 * 390  # 1-min tick proxy -> annual
    base_dir: Path = Path(__file__).resolve().parent.parent

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("MARKETSHIELD_ENV", "local"),
            random_seed=int(os.getenv("MARKETSHIELD_RANDOM_SEED", "42")),
            sim_ticks=int(os.getenv("MARKETSHIELD_SIM_TICKS", "2000")),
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


def get_logger(name: str = "marketshield", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger
