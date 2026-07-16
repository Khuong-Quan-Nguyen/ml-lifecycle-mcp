import pytest

from ml_lifecycle_mcp.forecasting import ForecastError, forecast_series


def test_forecast_returns_requested_horizon():
    values = [10, 12, 13, 12, 15, 16, 18, 17, 19, 21]
    result = forecast_series(values, horizon=3)
    assert len(result.forecast) == 3
    assert len(result.lower_80) == 3
    assert len(result.upper_80) == 3


def test_confidence_interval_bounds_are_ordered():
    values = [10, 12, 13, 12, 15, 16, 18, 17, 19, 21]
    result = forecast_series(values, horizon=5)
    for lo, point, hi in zip(result.lower_80, result.forecast, result.upper_80):
        assert lo <= point <= hi


def test_upward_trend_is_extrapolated():
    values = [1, 2, 3, 4, 5, 6, 7, 8]
    result = forecast_series(values, horizon=2)
    assert result.forecast[0] > values[-1]
    assert result.forecast[1] > result.forecast[0]


def test_seasonal_period_used_when_enough_data():
    # Two full cycles of a period-4 seasonal pattern.
    values = [10, 20, 10, 5, 11, 21, 11, 6]
    result = forecast_series(values, horizon=4, seasonal_periods=4)
    assert result.method == "holt_winters_seasonal"


def test_seasonal_period_falls_back_when_not_enough_data():
    values = [10, 20, 10, 5, 11]
    result = forecast_series(values, horizon=2, seasonal_periods=4)
    assert result.method == "holt_winters_trend"


def test_rejects_too_short_series():
    with pytest.raises(ForecastError):
        forecast_series([1, 2, 3], horizon=1)


def test_rejects_non_positive_horizon():
    with pytest.raises(ForecastError):
        forecast_series([1, 2, 3, 4, 5], horizon=0)


def test_rejects_non_finite_values():
    with pytest.raises(ForecastError):
        forecast_series([1, 2, float("nan"), 4, 5], horizon=1)
