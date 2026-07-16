"""
Small web front end for demoing the forecasting model without an MCP client.

Deliberately reuses the exact same `forecast_series` model and the same
default audit log path as the MCP server (server.py). Whether a call comes
from an MCP client (Claude Desktop, etc.) or this browser UI, it lands in
one shared audit_log.jsonl — the audit trail shouldn't care which door a
request came through.

This uses Starlette + uvicorn directly rather than adding FastAPI as a new
dependency, since both already ship as transitive dependencies of `mcp`.
"""

from __future__ import annotations

import json
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ml_lifecycle_mcp.audit import AuditLogger
from ml_lifecycle_mcp.forecasting import ForecastError, forecast_series

audit = AuditLogger()  # same default path as server.py -> one shared audit trail

STATIC_DIR = Path(__file__).parent / "static"


async def forecast_endpoint(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except json.JSONDecodeError:
        return JSONResponse({"error": "invalid JSON body"}, status_code=400)

    values = payload.get("values")
    horizon = payload.get("horizon")
    seasonal_periods = payload.get("seasonal_periods") or None

    if not isinstance(values, list) or not isinstance(horizon, int):
        return JSONResponse(
            {
                "error": "expected {'values': [number, ...], 'horizon': int, "
                "'seasonal_periods'?: int}"
            },
            status_code=400,
        )

    with audit.record(
        "forecast_timeseries_web",
        {"values": values, "horizon": horizon, "seasonal_periods": seasonal_periods},
    ) as ctx:
        try:
            result = forecast_series(values, horizon, seasonal_periods)
        except ForecastError as exc:
            ctx["output_summary"] = {"error": str(exc)}
            return JSONResponse({"error": str(exc)}, status_code=422)

        response = {
            "forecast": result.forecast,
            "lower_80": result.lower_80,
            "upper_80": result.upper_80,
            "method": result.method,
        }
        ctx["output_summary"] = {"method": result.method, "horizon": horizon}
        return JSONResponse(response)


async def audit_endpoint(request: Request) -> JSONResponse:
    try:
        limit = int(request.query_params.get("limit", 20))
    except ValueError:
        limit = 20
    entries = audit.read_all()[-limit:]
    entries.reverse()
    return JSONResponse({"entries": entries})


routes = [
    Route("/api/forecast", forecast_endpoint, methods=["POST"]),
    Route("/api/audit", audit_endpoint, methods=["GET"]),
    Mount("/", app=StaticFiles(directory=str(STATIC_DIR), html=True), name="static"),
]

app = Starlette(routes=routes)


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
