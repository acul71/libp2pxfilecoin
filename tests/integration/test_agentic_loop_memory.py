from __future__ import annotations

from pathlib import Path

from ai_agent.models import NegotiationContext, PolicyConstraints
from ai_agent.runtime import AINegotiationRuntime


def test_agentic_loop_writes_memory_and_reflection(tmp_path: Path) -> None:
    memory_path = tmp_path / "memory.jsonl"
    runtime = AINegotiationRuntime(
        agentic_loop_enabled=True,
        memory_store=None,
    )
    # Override default path for deterministic test isolation.
    runtime.memory_store.path = memory_path

    policy = PolicyConstraints(latency_ms_max=450, reliability_min=0.97, privacy_level="high")
    proposal = runtime.build_initial_proposal(
        policy,
        intent="Need private exchange under 450ms and 97% reliability",
        trace_id="trace-mem-1",
        agent_id="agent-test",
    )
    assert "latency_ms_max" in proposal

    decision = runtime.decide_response(
        context=NegotiationContext(
            trace_id="trace-mem-1",
            local_agent_id="agent-test",
            remote_agent_id="agent-peer",
        ),
        local_policy=policy,
        incoming_terms=proposal,
    )
    assert decision.phase in {"COMMIT", "COUNTER", "ABORT"}
    assert memory_path.exists()
