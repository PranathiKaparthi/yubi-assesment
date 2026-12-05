"""Baseline Ridge, Gradient-Boosted ML valuation, and split-conformal uncertainty calibration."""

from __future__ import annotations

import math

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from src.config import Settings
from src.domain.models import (
    BondObservation,
    InvariantCheckResult,
    PredictionInterval,
    ValuationPrediction,
)
from src.engine.features import FEATURE_NAMES, TrainingFeaturePipeline


class ValuSenseEngine:
    """Illiquid bond valuation with adaptive split-conformal prediction intervals."""

    _LEVELS: tuple[tuple[str, float], ...] = (("80%", 0.80), ("90%", 0.90), ("95%", 0.95))

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.pipeline = TrainingFeaturePipeline()
        self.baseline = Ridge(alpha=5.0, random_state=self.settings.random_seed)
        self.ml_model = HistGradientBoostingRegressor(
            max_iter=200,
            max_depth=5,
            learning_rate=0.06,
            min_samples_leaf=15,
            random_state=self.settings.random_seed,
        )
        self._conformal_q: dict[str, float] = {}
        self._cal_mean_bias: float = 0.0
        self._cal_se_bias: float = 0.0
        self._train_feature_medians: np.ndarray | None = None
        self._fitted = False

    @staticmethod
    def _illiquidity_scale(obs: BondObservation) -> float:
        """Heuristic positive scale factor reflecting illiquidity & quote staleness."""
        staleness = math.log1p(obs.days_since_last_trade) / 5.0
        quote_age = math.log1p(obs.quote_age_days) / 5.0
        low_trades = 0.35 if obs.trade_count_30d < 3 else 0.0
        return max(0.5, 1.0 + 0.35 * staleness + 0.25 * quote_age + low_trades)

    def fit_and_calibrate(
        self,
        train_obs: list[BondObservation],
        cal_obs: list[BondObservation],
    ) -> "ValuSenseEngine":
        if len(cal_obs) < self.settings.min_calibration_samples:
            raise ValueError(
                f"Insufficient calibration data ({len(cal_obs)} < {self.settings.min_calibration_samples})."
            )
        y_train = np.asarray([float(o.observed_price) for o in train_obs if o.observed_price is not None], dtype=np.float64)
        if y_train.size != len(train_obs):
            raise ValueError("All training observations must have observed_price.")
        y_cal = np.asarray([float(o.observed_price) for o in cal_obs if o.observed_price is not None], dtype=np.float64)
        if y_cal.size != len(cal_obs):
            raise ValueError("All calibration observations must have observed_price.")

        self.pipeline.fit(train_obs)
        x_tr_imp, x_tr_scaled = self.pipeline.transform(train_obs)
        self._train_feature_medians = np.median(x_tr_imp, axis=0)

        self.baseline.fit(x_tr_scaled, y_train)
        base_tr_preds = self.baseline.predict(x_tr_scaled)
        # Residual boosting: Ridge handles smooth yield-spread extrapolation, HGBR models nonlinear convexity/liquidity residuals
        self.ml_model.fit(x_tr_imp, y_train - base_tr_preds)

        # Calibrate conformal quantiles strictly on held-out calibration split
        x_cal_imp, x_cal_scaled = self.pipeline.transform(cal_obs)
        cal_preds = self.baseline.predict(x_cal_scaled) + self.ml_model.predict(x_cal_imp)
        scales = np.asarray([self._illiquidity_scale(o) for o in cal_obs], dtype=np.float64)
        nonconf_scores = np.abs(y_cal - cal_preds) / scales

        n_cal = len(cal_obs)
        self._conformal_q = {}
        for label, conf in self._LEVELS:
            # Finite-sample conformal quantile: ceil((n + 1) * conf) / n, capped at 1.0
            q_level = min(1.0, math.ceil((n_cal + 1) * conf) / n_cal)
            self._conformal_q[label] = float(np.quantile(nonconf_scores, q_level, method="higher"))

        # Parameter estimation confidence interval for mean residual bias (distinct from PIs)
        signed_err = y_cal - cal_preds
        self._cal_mean_bias = float(np.mean(signed_err))
        self._cal_se_bias = float(np.std(signed_err, ddof=1) / math.sqrt(n_cal))
        self._fitted = True
        return self

    def _explain_batch(self, x_imp: np.ndarray, x_scaled: np.ndarray, base_preds: np.ndarray) -> list[dict[str, float]]:
        """Vectorized batch local sensitivity attribution relative to training medians."""
        if self._train_feature_medians is None:
            raise RuntimeError("Feature medians unavailable before training.")
        n_rows, n_feats = x_imp.shape
        # Build (n_rows * n_feats, n_feats) perturbed matrix in one NumPy allocation
        perturbed_imp = np.repeat(x_imp, n_feats, axis=0)
        for f_idx in range(n_feats):
            perturbed_imp[f_idx::n_feats, f_idx] = self._train_feature_medians[f_idx]
        perturbed_scaled = self.pipeline.scaler.transform(perturbed_imp)
        alt_preds = (self.baseline.predict(perturbed_scaled) + self.ml_model.predict(perturbed_imp)).reshape(n_rows, n_feats)
        explanations: list[dict[str, float]] = []
        for i in range(n_rows):
            contribs = {
                name: round(float(base_preds[i] - alt_preds[i, f_idx]), 4)
                for f_idx, name in enumerate(FEATURE_NAMES)
            }
            explanations.append(dict(sorted(contribs.items(), key=lambda kv: abs(kv[1]), reverse=True)[:6]))
        return explanations

    def predict(self, observations: list[BondObservation]) -> list[ValuationPrediction]:
        if not self._fitted:
            raise RuntimeError("ValuSenseEngine must be fitted and calibrated before predict.")
        if not observations:
            return []

        x_imp, x_scaled = self.pipeline.transform(observations)
        base_preds = self.baseline.predict(x_scaled)
        ml_preds = base_preds + self.ml_model.predict(x_imp)
        explanations = self._explain_batch(x_imp, x_scaled, ml_preds)

        results: list[ValuationPrediction] = []
        for idx, obs in enumerate(observations):
            y_hat = float(ml_preds[idx])
            y_base = float(base_preds[idx])
            if not (math.isfinite(y_hat) and math.isfinite(y_base)):
                raise FloatingPointError(f"Non-finite prediction produced for {obs.instrument_id}.")

            scale = self._illiquidity_scale(obs)
            ood_score = self.pipeline.ood_z_distance(x_scaled[idx])
            unseen_iss = self.pipeline.is_unseen_issuer(obs.issuer_id)
            stale = obs.quote_age_days > self.settings.stale_days_threshold
            missing_key = obs.credit_spread_bps is None or obs.bid_ask_spread_bps is None

            is_ood = (ood_score > self.settings.ood_z_threshold) or unseen_iss
            ood_mult = 1.25 if is_ood else 1.0

            intervals: dict[str, PredictionInterval] = {}
            for label, conf in self._LEVELS:
                half_w = self._conformal_q[label] * scale * ood_mult
                lo = max(0.01, y_hat - half_w)
                hi = y_hat + half_w
                intervals[label] = PredictionInterval(
                    confidence_level=conf,
                    lower=round(lo, 4),
                    upper=round(hi, 4),
                    width=round(hi - lo, 4),
                )

            review_reasons: list[str] = []
            if ood_score > self.settings.ood_z_threshold:
                review_reasons.append(f"OOD_DISTANCE({ood_score:.2f}>{self.settings.ood_z_threshold})")
            if unseen_iss:
                review_reasons.append("UNSEEN_ISSUER")
            if stale:
                review_reasons.append(f"STALE_QUOTE({obs.quote_age_days}d)")
            if missing_key:
                review_reasons.append("MISSING_MARKET_FEATURES")
            if obs.trade_count_30d == 0:
                review_reasons.append("ZERO_30D_LIQUIDITY")

            # Verify interval & finiteness invariants
            p80, p90, p95 = intervals["80%"], intervals["90%"], intervals["95%"]
            ordered_ok = (
                p95.lower <= p90.lower <= p80.lower <= y_hat <= p80.upper <= p90.upper <= p95.upper
            )
            nonneg_width_ok = all(iv.width >= 0.0 for iv in (p80, p90, p95))
            finite_ok = math.isfinite(y_hat) and all(
                math.isfinite(iv.lower) and math.isfinite(iv.upper) for iv in (p80, p90, p95)
            )

            inv_checks = [
                InvariantCheckResult(
                    invariant_id="INV-ORDERED-INTERVALS",
                    passed=ordered_ok,
                    message="95% >= 90% >= 80% nested bounds and point estimate inside.",
                ),
                InvariantCheckResult(
                    invariant_id="INV-NONNEG-WIDTH",
                    passed=nonneg_width_ok,
                    message="All prediction interval widths are nonnegative.",
                ),
                InvariantCheckResult(
                    invariant_id="INV-FINITE-PREDICTION",
                    passed=finite_ok,
                    message="Point estimate and interval bounds are finite.",
                ),
            ]

            ci_lo = round(self._cal_mean_bias - 1.96 * self._cal_se_bias, 4)
            ci_hi = round(self._cal_mean_bias + 1.96 * self._cal_se_bias, 4)

            results.append(
                ValuationPrediction(
                    instrument_id=obs.instrument_id,
                    issuer_id=obs.issuer_id,
                    observation_date=obs.observation_date,
                    point_estimate=round(y_hat, 4),
                    baseline_estimate=round(y_base, 4),
                    intervals=intervals,
                    mean_error_ci_95=(ci_lo, ci_hi),
                    comparables=self.pipeline.find_comparables(obs, x_scaled[idx], k=3),
                    feature_contributions=explanations[idx],
                    is_ood=is_ood,
                    ood_score=round(ood_score, 4),
                    unseen_issuer=unseen_iss,
                    stale_quote=stale,
                    human_review_recommended=bool(review_reasons),
                    review_reasons=review_reasons,
                    model_version=self.settings.model_version,
                    data_version=self.settings.data_version,
                    invariant_checks=inv_checks,
                )
            )
        return results
