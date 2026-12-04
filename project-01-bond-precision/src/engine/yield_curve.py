"""Yield curve construction, interpolation, and scenario shifting."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline

from src.domain.models import InterpolationMethod


@dataclass(frozen=True)
class YieldCurvePoint:
    tenor_years: float
    zero_rate: float


class YieldCurve:
    """Deterministic zero-rate & discount-factor yield curve with multiple interpolators."""

    def __init__(
        self,
        points: list[YieldCurvePoint],
        method: InterpolationMethod = InterpolationMethod.LINEAR,
        compounding_freq: int = 2,
    ) -> None:
        if len(points) < 2:
            raise ValueError("YieldCurve requires at least 2 tenor points.")
        sorted_pts = sorted(points, key=lambda p: p.tenor_years)
        self.tenors = np.asarray([p.tenor_years for p in sorted_pts], dtype=np.float64)
        self.rates = np.asarray([p.zero_rate for p in sorted_pts], dtype=np.float64)
        if np.any(np.diff(self.tenors) <= 0):
            raise ValueError("YieldCurve tenors must be strictly increasing.")
        if not np.all(np.isfinite(self.tenors)) or not np.all(np.isfinite(self.rates)):
            raise ValueError("YieldCurve tenors and rates must be finite.")
        self.method = method
        self.compounding_freq = max(1, compounding_freq)
        self._dfs = np.asarray([self._rate_to_df(r, t) for r, t in zip(self.rates, self.tenors)], dtype=np.float64)
        self._spline = (
            CubicSpline(self.tenors, self.rates, bc_type="natural")
            if method == InterpolationMethod.NATURAL_CUBIC_SPLINE
            else None
        )

    def _rate_to_df(self, r: float, t: float) -> float:
        m = self.compounding_freq
        return float((1.0 + r / m) ** (-m * t))

    def zero_rate(self, t: float) -> float:
        if t <= 0.0:
            return float(self.rates[0])
        if t <= self.tenors[0]:
            return float(self.rates[0])
        if t >= self.tenors[-1]:
            return float(self.rates[-1])
        if self.method == InterpolationMethod.LINEAR:
            return float(np.interp(t, self.tenors, self.rates))
        if self.method == InterpolationMethod.NATURAL_CUBIC_SPLINE and self._spline is not None:
            return float(self._spline(t))
        if self.method == InterpolationMethod.LOG_LINEAR_DF:
            log_dfs = np.log(self._dfs)
            log_df = float(np.interp(t, self.tenors, log_dfs))
            df = math.exp(log_df)
            m = self.compounding_freq
            return float(m * (df ** (-1.0 / (m * t)) - 1.0))
        raise ValueError(f"Unsupported interpolation method: {self.method}")

    def discount_factor(self, t: float) -> float:
        if t <= 0.0:
            return 1.0
        if self.method == InterpolationMethod.LOG_LINEAR_DF and self.tenors[0] <= t <= self.tenors[-1]:
            log_df = float(np.interp(t, self.tenors, np.log(self._dfs)))
            return math.exp(log_df)
        r = self.zero_rate(t)
        return self._rate_to_df(r, t)

    def parallel_shift(self, shift_bps: float) -> "YieldCurve":
        delta = shift_bps / 10_000.0
        shifted = [YieldCurvePoint(float(t), float(r + delta)) for t, r in zip(self.tenors, self.rates)]
        return YieldCurve(shifted, method=self.method, compounding_freq=self.compounding_freq)
