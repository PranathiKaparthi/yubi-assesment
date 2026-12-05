"""Configuration and structured JSON logging for PortfolioGuard AI."""

from __future__ import annotations

import json
import logging
import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    env: str = "local"
    engine_version: str = "1.0.0"
    random_seed: int = 42
    num_accounts: int = 50
    trading_days: int = 504  # 2 years * 252 trading days/year
    annualization_factor: int = 252
    risk_free_rate: float = 0.04
    var_confidence: float = 0.95
    transaction_fee_bps: float = 5.0  # 5 bps per trade notional
    rebalance_interval_days: int = 21  # monthly (~21 trading days) + drift triggers
    drift_threshold: float = 0.03
    gateway_secret: str = field(default_factory=lambda: secrets.token_hex(32))
    base_dir: Path = Path(__file__).resolve().parent.parent

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("PORTFOLIOGUARD_ENV", "local"),
            random_seed=int(os.getenv("PORTFOLIOGUARD_RANDOM_SEED", "42")),
            num_accounts=int(os.getenv("PORTFOLIOGUARD_NUM_ACCOUNTS", "50")),
            trading_days=int(os.getenv("PORTFOLIOGUARD_TRADING_DAYS", "504")),
            gateway_secret=os.getenv("PORTFOLIOGUARD_GATEWAY_SECRET") or secrets.token_hex(32),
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


def get_logger(name: str = "portfolioguard", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger
