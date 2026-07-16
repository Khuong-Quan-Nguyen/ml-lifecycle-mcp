"""
Time series forecasting model.

Wraps statsmodels' Holt-Winters exponential smoothing behind a small,
typed interface so the MCP tool layer (server.py) never has to know
anything about statsmodels directly. Swapping in a different model later
(e.g. ARIMA, or a Borealis-style deep learning forecaster) only means
changing this file.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from statsmodels.tsa.holtwinters import ExponentialSmoothing


class ForecastError(ValueError):
    """Raised when the input series is unsuitable for forecasting."""


@dataclass
class ForecastResult:
    forecast: list[float]
    lower_80: list[float]
    upper_80: list[float]
    method: str


MIN_OBSERVATIONS = 4


def forecast_series(
    values: list[float],
    horizon: int,
    seasonal_periods: int | None = None,
) -> ForecastResult:
    """
    Forecast `horizon` future points from a univariate series.

    Uses additive Holt-Winters exponential smoothing. If `seasonal_periods`
    is given and there's enough data for at least two full seasonal cycles,
    seasonality is modeled explicitly; otherwise falls back to a trend-only
    model. Confidence intervals are approximated from the in-sample residual
    standard deviation (adequate for a lightweight service; a production
    system with tighter SLAs would use statsmodels' simulation-based
    intervals instead).
    """
    if horizon < 1:
        raise ForecastError("horizon must be a positive integer")
    if len(values) < MIN_OBSERVATIONS:
        raise ForecastError(
            f"need at least {MIN_OBSERVATIONS} observations, got {len(values)}"
        )
    if any(v is None or not np.isfinite(v) for v in values):
        raise ForecastError("series contains null or non-finite values")

    use_seasonal = (
        seasonal_periods is not None
        and seasonal_periods >= 2
        and len(values) >= 2 * seasonal_periods
    )

    series = np.asarray(values, dtype=float)

    model = ExponentialSmoothing(
        series,
        trend="add",
        seasonal="add" if use_seasonal else None,
        seasonal_periods=seasonal_periods if use_seasonal else None,
        initialization_method="estimated",
    )
    fitted = model.fit(optimized=True)

    point_forecast = fitted.forecast(horizon)
    residual_std = float(np.std(fitted.resid)) if len(fitted.resid) > 0 else 0.0
    # ~80% interval under a normal-residual approximation
    margin = 1.2816 * residual_std

    return ForecastResult(
        forecast=[round(float(v), 4) for v in point_forecast],
        lower_80=[round(float(v) - margin, 4) for v in point_forecast],
        upper_80=[round(float(v) + margin, 4) for v in point_forecast],
        method="holt_winters_seasonal" if use_seasonal else "holt_winters_trend",
    )
