"""Simple persistent memory backend for agentic negotiation runs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class MemoryRecord:
    trace_id: str
    agent_id: str
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(
        default_factory=lambda: datetime.now(tz=UTC).isoformat(),
    )


class JsonlMemoryStore:
    """Append-only JSONL store with simple in-memory filtering."""

    def __init__(self, path: str = "artifacts/memory/agent_memory.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: MemoryRecord) -> None:
        with self.path.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(asdict(record)) + "\n")

    def recent(
        self, *, agent_id: str, limit: int = 20, kind: str | None = None
    ) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = self.path.read_text(encoding="utf-8").splitlines()
        results: list[dict[str, Any]] = []
        for line in reversed(rows):
            if not line.strip():
                continue
            payload = json.loads(line)
            if payload.get("agent_id") != agent_id:
                continue
            if kind and payload.get("kind") != kind:
                continue
            results.append(payload)
            if len(results) >= limit:
                break
        return list(reversed(results))
