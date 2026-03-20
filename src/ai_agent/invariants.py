"""Protocol safety checks and formal-model artifact export."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from .models import PolicyConstraints


@dataclass(slots=True)
class InvariantResult:
    ok: bool
    code: str = "OK"
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class ProtocolInvariantChecker:
    """Validate generated/received protocol terms against local policy."""

    def validate_terms(
        self,
        terms: dict[str, object],
        local_policy: PolicyConstraints,
        *,
        phase: str,
    ) -> InvariantResult:
        required = {"latency_ms_max", "reliability_min", "privacy_level"}
        missing = sorted(required.difference(terms.keys()))
        if missing:
            return InvariantResult(
                ok=False,
                code="INVALID_SCHEMA",
                reason=f"missing required terms: {', '.join(missing)}",
            )

        try:
            latency = int(terms["latency_ms_max"])
            reliability = float(terms["reliability_min"])
            privacy = str(terms["privacy_level"])
        except (TypeError, ValueError):
            return InvariantResult(
                ok=False,
                code="INVALID_SCHEMA",
                reason="term types are invalid",
            )

        if latency <= 0 or latency > 120_000:
            return InvariantResult(
                ok=False,
                code="ECONOMIC_GUARDRAIL",
                reason="latency bound outside allowed range",
            )
        if reliability < 0.0 or reliability > 1.0:
            return InvariantResult(
                ok=False,
                code="ECONOMIC_GUARDRAIL",
                reason="reliability outside [0,1]",
            )
        if privacy not in {"standard", "high"}:
            return InvariantResult(
                ok=False,
                code="POLICY_DENIED",
                reason="privacy level not in allowlist",
            )

        # Never permit weaker terms than local policy at COMMIT time.
        if phase.upper() == "COMMIT":
            if latency > local_policy.latency_ms_max:
                return InvariantResult(
                    ok=False,
                    code="POLICY_DENIED",
                    reason="latency weaker than local policy",
                )
            if reliability < local_policy.reliability_min:
                return InvariantResult(
                    ok=False,
                    code="POLICY_DENIED",
                    reason="reliability weaker than local policy",
                )
            if (
                local_policy.privacy_level != "standard"
                and privacy != local_policy.privacy_level
            ):
                return InvariantResult(
                    ok=False,
                    code="POLICY_DENIED",
                    reason="privacy weaker than local policy",
                )

        return InvariantResult(ok=True)


def export_formal_model_artifact(
    *,
    trace_id: str,
    transitions: list[dict[str, Any]],
    output_dir: str = "artifacts/formal_models",
) -> Path:
    """Persist compact transition model JSON for external model checking."""
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    payload = {
        "trace_id": trace_id,
        "states": ["HELLO", "PROPOSE", "COUNTER", "COMMIT", "ABORT"],
        "actions": [item.get("action", "UNKNOWN") for item in transitions],
        "guards": [item.get("guard", "none") for item in transitions],
        "transitions": transitions,
    }
    target = path / f"{trace_id}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target
