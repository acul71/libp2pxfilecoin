"""Shared datatypes for the AI-agent negotiation layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PolicyConstraints:
    """Normalized constraints extracted from user intent."""

    latency_ms_max: int = 500
    reliability_min: float = 0.95
    privacy_level: str = "standard"
    allow_counter: bool = True
    additional_constraints: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class NegotiationContext:
    """Current context used by negotiator for decisions."""

    trace_id: str
    local_agent_id: str
    remote_agent_id: str
    round_index: int = 0


@dataclass(slots=True)
class AgentDecision:
    """Negotiator output mapped to protocol phase + payload."""

    phase: str
    payload: dict[str, Any]
