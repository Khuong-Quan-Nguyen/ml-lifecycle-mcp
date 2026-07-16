"""
Audit logging for MCP tool calls.

Every tool invocation on this server is recorded as a structured JSON line:
who called what, with what shape of input, how long it took, and whether it
succeeded. This mirrors the audit-trail pattern from the ai-governance-gateway
project — the goal is the same: an ML system should be able to answer
"what happened, when, and with what inputs" without reading application logs.

We deliberately log input *shape* (lengths, types, param names) rather than
raw values by default, since forecasting inputs may be sensitive business
data. Set `log_values=True` only in trusted/dev environments.
"""

from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


@dataclass
class AuditEntry:
    call_id: str
    tool: str
    timestamp: str
    input_summary: dict[str, Any]
    duration_ms: float
    status: str
    error: str | None = None
    output_summary: dict[str, Any] | None = None


@dataclass
class AuditLogger:
    """Writes one JSON line per tool call to `log_path`."""

    log_path: Path = field(default_factory=lambda: Path("audit_log.jsonl"))
    log_values: bool = False

    def __post_init__(self) -> None:
        self.log_path = Path(self.log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def record(self, tool: str, inputs: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """
        Usage:
            with audit.record("forecast_timeseries", {"values": values, "horizon": h}) as ctx:
                result = do_work()
                ctx["output_summary"] = {"forecast_len": len(result)}
        """
        call_id = str(uuid.uuid4())
        start = time.perf_counter()
        ctx: dict[str, Any] = {"output_summary": None}
        status = "success"
        error: str | None = None
        try:
            yield ctx
        except Exception as exc:  # noqa: BLE001 - we re-raise after logging
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            entry = AuditEntry(
                call_id=call_id,
                tool=tool,
                timestamp=datetime.now(timezone.utc).isoformat(),
                input_summary=self._summarize(inputs),
                duration_ms=round(duration_ms, 3),
                status=status,
                error=error,
                output_summary=ctx.get("output_summary"),
            )
            self._write(entry)

    def _summarize(self, inputs: dict[str, Any]) -> dict[str, Any]:
        if self.log_values:
            return inputs
        summary: dict[str, Any] = {}
        for key, value in inputs.items():
            if isinstance(value, (list, tuple)):
                summary[key] = {"type": type(value).__name__, "length": len(value)}
            else:
                summary[key] = {"type": type(value).__name__, "value": value}
        return summary

    def _write(self, entry: AuditEntry) -> None:
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(entry)) + "\n")

    def read_all(self) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        with self.log_path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
