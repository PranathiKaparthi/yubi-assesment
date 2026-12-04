"""Runtime configuration and structured JSON logging setup for VoiceGuard AI."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Immutable application configuration with secure local-first defaults."""

    env: str = "local"
    engine_version: str = "1.0.0"
    policy_version: str = "v1.0.0"
    random_seed: int = 42
    db_path: Path = Path("reports/voiceguard_audit.db")
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_transcript_chars: int = 500_000
    max_utterances_per_call: int = 2_000
    worker_count: int = 4
    batch_size: int = 500
    max_retries: int = 2
    audit_timeout_seconds: float = 5.0
    llm_enabled: bool = False
    llm_endpoint: str = ""
    base_dir: Path = Path(__file__).resolve().parent.parent

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            env=os.getenv("VOICEGUARD_ENV", "local"),
            policy_version=os.getenv("VOICEGUARD_POLICY_VERSION", "v1.0.0"),
            random_seed=int(os.getenv("VOICEGUARD_RANDOM_SEED", "42")),
            db_path=Path(os.getenv("VOICEGUARD_DB_PATH", "reports/voiceguard_audit.db")),
            max_upload_bytes=int(os.getenv("VOICEGUARD_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024))),
            worker_count=max(1, int(os.getenv("VOICEGUARD_WORKERS", "4"))),
            llm_enabled=os.getenv("VOICEGUARD_LLM_ENABLED", "false").lower() == "true",
            llm_endpoint=os.getenv("VOICEGUARD_LLM_ENDPOINT", ""),
        )


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter that redacts sensitive fields."""

    _SENSITIVE_KEYS = frozenset({"password", "api_key", "token", "secret", "pan", "aadhaar", "otp"})

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra_data", None)
        if isinstance(extra, dict):
            sanitized = {
                k: ("[REDACTED]" if k.lower() in self._SENSITIVE_KEYS else v)
                for k, v in extra.items()
            }
            payload["data"] = sanitized
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str = "voiceguard", level: int = logging.INFO) -> logging.Logger:
    """Create or return a structured JSON logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger
