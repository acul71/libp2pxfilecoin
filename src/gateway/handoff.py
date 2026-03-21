"""JSON handoff file format for BLE gateway → py-libp2p dial."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any


@dataclass
class HandoffPayload:
    """Bootstrap material produced by the BLE gateway for a libp2p client."""

    multiaddr: str
    source: str = "ble_gateway"
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "multiaddr": self.multiaddr,
            "source": self.source,
        }
        if self.note:
            d["note"] = self.note
        d.update(self.extra)
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HandoffPayload:
        if "multiaddr" not in data or not isinstance(data["multiaddr"], str):
            raise ValueError("handoff JSON must contain a string 'multiaddr'")
        extra = {k: v for k, v in data.items() if k not in {"multiaddr", "source", "note"}}
        return cls(
            multiaddr=data["multiaddr"].strip(),
            source=str(data.get("source", "ble_gateway")),
            note=str(data.get("note", "")),
            extra=extra,
        )


def save_handoff(path: str | Path, payload: HandoffPayload) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload.to_dict(), indent=2), encoding="utf-8")
    return p


def load_handoff(path: str | Path) -> HandoffPayload:
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("handoff file must contain a JSON object")
    return HandoffPayload.from_dict(raw)
