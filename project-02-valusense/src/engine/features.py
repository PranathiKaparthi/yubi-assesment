"""Training-only feature preprocessing and comparable-instrument matcher (leakage-free)."""

from __future__ import annotations

import math

import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from src.domain.models import RATING_SCORE, BondObservation, ComparableAssetMatch

FEATURE_NAMES: tuple[str, ...] = (
    "years_to_maturity",
    "coupon_rate_pct",
    "rating_score",
    "benchmark_yield_pct",
    "credit_spread_bps",
    "log_days_since_trade",
    "bid_ask_spread_bps",
    "issuer_leverage",
    "trade_count_30d",
    "quote_age_days",
    "missing_spread_flag",
    "missing_bid_ask_flag",
    "duration_proxy_x_spread",
)


def extract_raw_feature_row(obs: BondObservation) -> list[float]:
    ytm_yrs = obs.years_to_maturity
    spread = obs.credit_spread_bps if obs.credit_spread_bps is not None else float("nan")
    ba = obs.bid_ask_spread_bps if obs.bid_ask_spread_bps is not None else float("nan")
    lev = obs.issuer_leverage if obs.issuer_leverage is not None else float("nan")
    dur_proxy = ytm_yrs / (1.0 + max(0.0, obs.benchmark_yield_pct) / 100.0)
    dur_x_spread = dur_proxy * (spread / 100.0) if not math.isnan(spread) else float("nan")
    return [
        ytm_yrs,
        obs.coupon_rate_pct,
        RATING_SCORE[obs.credit_rating],
        obs.benchmark_yield_pct,
        spread,
        math.log1p(obs.days_since_last_trade),
        ba,
        lev,
        float(obs.trade_count_30d),
        float(obs.quote_age_days),
        1.0 if obs.credit_spread_bps is None else 0.0,
        1.0 if obs.bid_ask_spread_bps is None else 0.0,
        dur_x_spread,
    ]


class TrainingFeaturePipeline:
    """Fits imputer, scaler, and comparable index strictly on training observations."""

    def __init__(self) -> None:
        self.imputer = SimpleImputer(strategy="median")
        self.scaler = StandardScaler()
        self._train_obs: list[BondObservation] = []
        self._train_x_scaled: np.ndarray | None = None
        self._seen_issuers: set[str] = set()
        self._fitted = False

    def fit(self, train_obs: list[BondObservation]) -> "TrainingFeaturePipeline":
        raw_mat = np.asarray([extract_raw_feature_row(o) for o in train_obs], dtype=np.float64)
        imputed = self.imputer.fit_transform(raw_mat)
        scaled = self.scaler.fit_transform(imputed)
        self._train_obs = list(train_obs)
        self._train_x_scaled = scaled
        self._seen_issuers = {o.issuer_id for o in train_obs}
        self._fitted = True
        return self

    def transform(self, observations: list[BondObservation]) -> tuple[np.ndarray, np.ndarray]:
        if not self._fitted:
            raise RuntimeError("Feature pipeline must be fit on training data before transform.")
        raw_mat = np.asarray([extract_raw_feature_row(o) for o in observations], dtype=np.float64)
        imputed = self.imputer.transform(raw_mat)
        scaled = self.scaler.transform(imputed)
        return imputed, scaled

    def ood_z_distance(self, scaled_row: np.ndarray) -> float:
        """Root-mean-square standardized z-distance relative to training distribution."""
        return float(np.sqrt(np.mean(scaled_row**2)))

    def is_unseen_issuer(self, issuer_id: str) -> bool:
        return issuer_id not in self._seen_issuers

    def find_comparables(self, obs: BondObservation, scaled_row: np.ndarray, k: int = 3) -> list[ComparableAssetMatch]:
        if self._train_x_scaled is None or not self._train_obs:
            return []
        diffs = self._train_x_scaled - scaled_row[None, :]
        dists = np.sqrt(np.sum(diffs**2, axis=1))
        # Penalize rating/sector mismatch softly so comparables remain financially relevant
        for idx, tr in enumerate(self._train_obs):
            if tr.sector != obs.sector:
                dists[idx] += 1.5
            if tr.observed_price is None:
                dists[idx] += 1e6
        top_idxs = np.argsort(dists)[:k]
        matches: list[ComparableAssetMatch] = []
        for idx in top_idxs:
            tr = self._train_obs[int(idx)]
            if tr.observed_price is None:
                continue
            matches.append(
                ComparableAssetMatch(
                    instrument_id=tr.instrument_id,
                    issuer_id=tr.issuer_id,
                    sector=tr.sector,
                    credit_rating=tr.credit_rating.value,
                    years_to_maturity=round(tr.years_to_maturity, 2),
                    observed_price=round(float(tr.observed_price), 4),
                    distance=round(float(dists[int(idx)]), 4),
                )
            )
        return matches
