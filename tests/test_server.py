"""
These tests call the tool function directly (FastMCP's @mcp.tool() decorator
returns the original callable), rather than spinning up the full MCP
stdio/transport stack. That keeps the tests fast and deterministic while
still exercising the real forecasting + audit-logging path a client's tool
call would hit.
"""

import pytest

from ml_lifecycle_mcp.server import forecast_timeseries


def test_forecast_tool_happy_path():
    result = forecast_timeseries(values=[1, 2, 3, 4, 5, 6, 7, 8], horizon=3)
    assert set(result.keys()) == {"forecast", "lower_80", "upper_80", "method"}
    assert len(result["forecast"]) == 3


def test_forecast_tool_raises_clean_value_error_on_bad_input():
    with pytest.raises(ValueError):
        forecast_timeseries(values=[1, 2], horizon=1)


def test_forecast_tool_writes_an_audit_entry():
    from ml_lifecycle_mcp.server import audit

    before = len(audit.read_all())
    forecast_timeseries(values=[1, 2, 3, 4, 5, 6], horizon=1)
    after = len(audit.read_all())
    assert after == before + 1
