"""Canonical negotiation envelope used across wire actions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from typing import Any
from uuid import uuid4


def canonical_json_bytes(value: dict[str, Any]) -> bytes:
    """Serialize using deterministic JSON rules for signing."""
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(slots=True)
class NegotiationEnvelope:
    """Wire envelope for negotiation protocol v1."""

    protocol_id: str
    phase: str
    sender_peer_id: str
    payload: dict[str, Any]
    trace_id: str = field(default_factory=lambda: str(uuid4()))
    msg_id: str = field(default_factory=lambda: str(uuid4()))
    timestamp_ms: int = 0
    ttl_ms: int = 15_000
    signature: str = ""

    def signable_dict(self) -> dict[str, Any]:
        """Fields covered by signature."""
        data = asdict(self)
        data.pop("signature", None)
        return data

    def signable_bytes(self) -> bytes:
        """Deterministic encoded payload used by signer."""
        return canonical_json_bytes(self.signable_dict())

    def to_dict(self) -> dict[str, Any]:
        """Full dictionary payload including signature."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NegotiationEnvelope":
        """Construct envelope from parsed data."""
        return cls(
            protocol_id=data["protocol_id"],
            phase=data["phase"],
            sender_peer_id=data["sender_peer_id"],
            payload=dict(data.get("payload", {})),
            trace_id=data.get("trace_id", str(uuid4())),
            msg_id=data.get("msg_id", str(uuid4())),
            timestamp_ms=int(data.get("timestamp_ms", 0)),
            ttl_ms=int(data.get("ttl_ms", 15_000)),
            signature=data.get("signature", ""),
        )
