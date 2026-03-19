"""Simple metrics collector and trace exporter for negotiation runs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
from statistics import mean
from typing import Any


@dataclass(slots=True)
class TraceEvent:
    trace_id: str
    phase: str
    timestamp_ms: int
    detail: dict[str, Any] = field(default_factory=dict)


class MetricsCollector:
    """Collect utility/security metrics and per-trace event logs."""

    def __init__(self) -> None:
        self._events: list[TraceEvent] = []
        self._started: dict[str, int] = {}
        self._ended: dict[str, int] = {}
        self._status: dict[str, str] = {}
        self._abort_codes: dict[str, int] = {}

    def record_start(self, trace_id: str, timestamp_ms: int) -> None:
        self._started[trace_id] = timestamp_ms
        self._status.setdefault(trace_id, "running")

    def record_phase(
        self, trace_id: str, phase: str, timestamp_ms: int, detail: dict[str, Any] | None = None
    ) -> None:
        self._events.append(
            TraceEvent(
                trace_id=trace_id,
                phase=phase,
                timestamp_ms=timestamp_ms,
                detail=detail or {},
            )
        )

    def record_commit(self, trace_id: str, timestamp_ms: int) -> None:
        self._ended[trace_id] = timestamp_ms
        self._status[trace_id] = "committed"

    def record_abort(self, trace_id: str, timestamp_ms: int, reason_code: str) -> None:
        self._ended[trace_id] = timestamp_ms
        self._status[trace_id] = "aborted"
        self._abort_codes[reason_code] = self._abort_codes.get(reason_code, 0) + 1
        self.record_phase(trace_id, "ABORT", timestamp_ms, {"reason_code": reason_code})

    def summary(self) -> dict[str, Any]:
        completed = [tid for tid, status in self._status.items() if status in {"committed", "aborted"}]
        committed = [tid for tid, status in self._status.items() if status == "committed"]
        latencies = []
        for trace_id in completed:
            if trace_id in self._started and trace_id in self._ended:
                latencies.append(self._ended[trace_id] - self._started[trace_id])

        return {
            "total_runs": len(self._status),
            "completed_runs": len(completed),
            "committed_runs": len(committed),
            "abort_reasons": dict(self._abort_codes),
            "success_rate": (len(committed) / len(completed)) if completed else 0.0,
            "avg_latency_ms": mean(latencies) if latencies else 0.0,
            "generated_at": datetime.now(UTC).isoformat(),
        }

    def export_trace(self, trace_id: str, output_path: str | Path) -> None:
        payload = {
            "trace_id": trace_id,
            "status": self._status.get(trace_id, "unknown"),
            "events": [asdict(event) for event in self._events if event.trace_id == trace_id],
            "summary": self.summary(),
        }
        Path(output_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
