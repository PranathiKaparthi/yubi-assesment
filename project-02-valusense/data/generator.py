"""Reproducible synthetic illiquid corporate bond dataset generator with chronological splits."""

from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from src.domain.models import RATING_SCORE, BondObservation, CreditRating


def _synthetic_fair_price(
    years_to_mat: float,
    coupon_pct: float,
    bench_yield_pct: float,
    spread_bps: float,
    days_since_trade: int,
    bid_ask_bps: float,
    leverage: float,
    is_shock: bool,
    rng: random.Random,
) -> float:
    """Realistic fixed-income pricing kernel + illiquidity discount + heteroscedastic noise."""
    ytm = (bench_yield_pct / 100.0) + (spread_bps / 10_000.0) + (0.0012 * max(0.0, leverage - 2.0))
    ytm = max(0.005, ytm)
    # Approximate semi-annual bond PV
    m = 2
    n_periods = max(1, int(round(years_to_mat * m)))
    cpn = 100.0 * (coupon_pct / 100.0) / m
    pv = sum(cpn / ((1.0 + ytm / m) ** k) for k in range(1, n_periods + 1))
    pv += 100.0 / ((1.0 + ytm / m) ** n_periods)
    illiq_discount = 0.008 * math.log1p(days_since_trade) + 0.003 * (bid_ask_bps / 50.0)
    noise_scale = 0.45 + 0.25 * math.log1p(days_since_trade) / 3.0 + (2.5 if is_shock else 0.0)
    shock_drag = -6.5 if is_shock else 0.0
    price = pv - illiq_discount + shock_drag + rng.gauss(0.0, noise_scale)
    return round(max(20.0, min(160.0, price)), 4)


def generate_chronological_splits(
    n_train: int = 800,
    n_cal: int = 300,
    n_test: int = 350,
    seed: int = 42,
) -> tuple[list[BondObservation], list[BondObservation], list[BondObservation]]:
    """Generate strictly chronological train / calibration / test splits with unseen issuers & shocks in test."""
    rng = random.Random(seed)
    sectors = ["FINANCIALS", "INFRASTRUCTURE", "ENERGY", "MANUFACTURING", "TELECOM"]
    ratings = list(CreditRating)
    train_issuers = [f"ISS-{i:03d}" for i in range(1, 36)]
    unseen_test_issuers = [f"ISS-UNSEEN-{i:02d}" for i in range(1, 7)]

    def _gen_block(
        count: int,
        start_day: date,
        span_days: int,
        issuers: list[str],
        prefix: str,
        allow_shock: bool = False,
        inject_missing: bool = True,
    ) -> list[BondObservation]:
        out: list[BondObservation] = []
        for i in range(count):
            obs_dt = start_day + timedelta(days=int(i / max(1, count) * span_days))
            mat_yrs = rng.uniform(1.5, 12.0)
            mat_dt = obs_dt + timedelta(days=int(mat_yrs * 365.25))
            rating = rng.choice(ratings)
            r_score = RATING_SCORE[rating]
            true_spread = 55.0 + (r_score - 1.0) * 85.0 + rng.uniform(-15.0, 40.0)
            bench = round(rng.uniform(5.5, 7.6), 3)
            cpn = round(bench + true_spread / 100.0 + rng.uniform(-0.8, 0.8), 3)
            cpn = max(1.0, cpn)
            days_trade = rng.choice([1, 3, 7, 15, 35, 75, 140])
            true_ba = round(8.0 + 4.5 * math.log1p(days_trade) + r_score * 3.0, 2)
            true_lev = round(1.2 + 0.65 * r_score + rng.uniform(-0.3, 0.8), 2)
            trades_30d = 0 if days_trade > 30 else rng.randint(1, 25)
            quote_age = 0 if days_trade <= 7 else rng.randint(2, 35)
            is_shock = allow_shock and (i % 10 == 0)
            if is_shock:
                true_spread += 420.0
                true_ba += 180.0
                quote_age = max(quote_age, 22)

            fair_px = _synthetic_fair_price(
                mat_yrs, cpn, bench, true_spread, days_trade, true_ba, true_lev, is_shock, rng
            )
            obs_spread = None if (inject_missing and rng.random() < 0.06) else round(true_spread, 2)
            obs_ba = None if (inject_missing and rng.random() < 0.06) else true_ba
            obs_lev = None if (inject_missing and rng.random() < 0.05) else true_lev

            out.append(
                BondObservation(
                    instrument_id=f"{prefix}-{i:05d}",
                    issuer_id=rng.choice(issuers),
                    sector=rng.choice(sectors),
                    observation_date=obs_dt,
                    maturity_date=mat_dt,
                    coupon_rate_pct=cpn,
                    credit_rating=rating,
                    benchmark_yield_pct=bench,
                    credit_spread_bps=obs_spread,
                    days_since_last_trade=days_trade,
                    bid_ask_spread_bps=obs_ba,
                    issuer_leverage=obs_lev,
                    trade_count_30d=trades_30d,
                    quote_age_days=quote_age,
                    observed_price=fair_px,
                    is_shock_regime=is_shock,
                )
            )
        return out

    train = _gen_block(n_train, date(2023, 1, 2), 360, train_issuers, "TRN", allow_shock=False)
    cal = _gen_block(n_cal, date(2024, 1, 5), 140, train_issuers, "CAL", allow_shock=False)
    test_normal = _gen_block(n_test - 40, date(2024, 6, 1), 150, train_issuers, "TST", allow_shock=True)
    test_unseen = _gen_block(40, date(2024, 11, 1), 30, unseen_test_issuers, "OOD", allow_shock=True)
    return train, cal, test_normal + test_unseen


def save_sample_data(base_dir: Path) -> None:
    sample_dir = base_dir / "data" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    train, cal, test = generate_chronological_splits(n_train=300, n_cal=100, n_test=120, seed=42)
    payload = {
        "train": [x.model_dump(mode="json") for x in train],
        "calibration": [x.model_dump(mode="json") for x in cal],
        "test": [x.model_dump(mode="json") for x in test],
    }
    (sample_dir / "sample_illiquid_bonds.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
