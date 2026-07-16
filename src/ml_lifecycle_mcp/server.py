"""
MCP server entry point.

Exposes a single tool, `forecast_timeseries`, backed by the forecasting
model in forecasting.py. Every call is wrapped in the audit logger so the
server has a built-in record of what was requested and what was returned,
independent of whatever logging the MCP host application does.

Run directly for local/stdio use (e.g. from Claude Desktop config):
    python -m ml_lifecycle_mcp.server
"""

from __future__ import annotations

from typing import TypedDict

from mcp.server.fastmcp import FastMCP

from ml_lifecycle_mcp.audit import AuditLogger
from ml_lifecycle_mcp.forecasting import ForecastError, forecast_series

mcp = FastMCP("ml-lifecycle-mcp")
audit = AuditLogger()


class ForecastResponse(TypedDict):
    forecast: list[float]
    lower_80: list[float]
    upper_80: list[float]
    method: str


@mcp.tool()
def forecast_timeseries(
    values: list[float],
    horizon: int,
    seasonal_periods: int | None = None,
) -> ForecastResponse:
    """
    Forecast future values of a univariate time series.

    Args:
        values: Historical observations in chronological order (minimum 4 points).
        horizon: Number of future steps to forecast.
        seasonal_periods: Length of one seasonal cycle (e.g. 12 for monthly data
            with yearly seasonality), if the series is seasonal. Omit if unknown
            or the series is too short to estimate seasonality reliably.

    Returns:
        Point forecast plus an approximate 80% confidence interval, and the
        method actually used (seasonal models silently fall back to a
        trend-only model if there isn't enough data for the requested period).
    """
    with audit.record(
        "forecast_timeseries",
        {"values": values, "horizon": horizon, "seasonal_periods": seasonal_periods},
    ) as ctx:
        try:
            result = forecast_series(values, horizon, seasonal_periods)
        except ForecastError as exc:
            # Re-raise as a plain ValueError so FastMCP surfaces a clean
            # tool-call error to the client instead of a stack trace.
            raise ValueError(str(exc)) from exc

        response: ForecastResponse = {
            "forecast": result.forecast,
            "lower_80": result.lower_80,
            "upper_80": result.upper_80,
            "method": result.method,
        }
        ctx["output_summary"] = {"method": result.method, "horizon": horizon}
        return response


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
