"""Save reproducible sample market event stream for MarketShield."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from src.engine.adversarial_sim import generate_adversarial_event_stream


def save_sample_events(base_dir: Path, ticks: int = 500, seed: int = 42) -> None:
    sample_dir = base_dir / "data" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    events = generate_adversarial_event_stream(ticks=ticks, seed=seed)
    (sample_dir / "sample_market_events.json").write_text(
        json.dumps([asdict(e) for e in events], indent=2), encoding="utf-8"
    )
