"""Config-selectable planner/executor/reflection loop for negotiation runtime."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .memory import JsonlMemoryStore, MemoryRecord
from .models import AgentDecision, PolicyConstraints


@dataclass(slots=True)
class PlanStep:
    step_id: str
    action: str
    input_data: dict[str, Any]


class AgenticLoop:
    """
    Minimal loop:
    Goal -> Plan -> ToolCalls (simulated) -> Observe -> Reflect -> NextStep.
    """

    def __init__(self, memory_store: JsonlMemoryStore) -> None:
        self.memory_store = memory_store

    def build_plan(self, *, trace_id: str, goal: str, agent_id: str) -> list[PlanStep]:
        steps = [
            PlanStep(
                step_id=f"{trace_id}-s1",
                action="extract_constraints",
                input_data={"goal": goal},
            ),
            PlanStep(
                step_id=f"{trace_id}-s2",
                action="draft_terms",
                input_data={"strategy": "policy_first"},
            ),
            PlanStep(
                step_id=f"{trace_id}-s3",
                action="negotiate",
                input_data={"mode": "counter_then_commit"},
            ),
        ]
        self.memory_store.append(
            MemoryRecord(
                trace_id=trace_id,
                agent_id=agent_id,
                kind="plan",
                payload={"goal": goal, "steps": [asdict(s) for s in steps]},
            )
        )
        return steps

    def inject_memory_hints(
        self, *, agent_id: str, terms: dict[str, object]
    ) -> dict[str, object]:
        recent_reflections = self.memory_store.recent(
            agent_id=agent_id,
            kind="reflection",
            limit=5,
        )
        if not recent_reflections:
            return terms
        # Deterministic nudge: keep reliability no lower than best previous outcome.
        reliabilities = [
            float(item.get("payload", {}).get("policy_delta", {}).get("reliability_min", 0.0))
            for item in recent_reflections
        ]
        max_prev = max(reliabilities) if reliabilities else 0.0
        merged = dict(terms)
        merged["reliability_min"] = max(float(merged.get("reliability_min", 0.0)), max_prev)
        return merged

    def reflect(
        self,
        *,
        trace_id: str,
        agent_id: str,
        decision: AgentDecision,
        local_policy: PolicyConstraints,
    ) -> dict[str, Any]:
        reflection = {
            "what_worked": "constraints respected" if decision.phase != "ABORT" else "abort safeguarded",
            "what_failed": "policy mismatch" if decision.phase == "ABORT" else "",
            "policy_delta": {
                "reliability_min": local_policy.reliability_min,
                "privacy_level": local_policy.privacy_level,
            },
            "decision_phase": decision.phase,
        }
        self.memory_store.append(
            MemoryRecord(
                trace_id=trace_id,
                agent_id=agent_id,
                kind="reflection",
                payload=reflection,
            )
        )
        return reflection
