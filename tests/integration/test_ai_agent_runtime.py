from __future__ import annotations

from ai_agent.models import NegotiationContext, PolicyConstraints
from ai_agent.runtime import AINegotiationRuntime
from protocol.negotiation_fsm import NegotiationPhase


def test_policy_extraction_from_intent() -> None:
    runtime = AINegotiationRuntime()
    policy = runtime.build_policy(
        "Need private exchange under 420ms and 98% reliability with must-audit"
    )
    assert policy.latency_ms_max == 420
    assert policy.reliability_min == 0.98
    assert policy.privacy_level == "high"
    assert policy.additional_constraints["must_audit"] is True


def test_negotiator_counter_then_commit_flow() -> None:
    runtime = AINegotiationRuntime()
    local_policy = PolicyConstraints(
        latency_ms_max=450, reliability_min=0.97, privacy_level="high"
    )
    context = NegotiationContext(
        trace_id="trace-ai",
        local_agent_id="server-ai",
        remote_agent_id="client-ai",
    )

    # First proposal is too weak: should counter.
    decision_1 = runtime.decide_response(
        context=context,
        local_policy=local_policy,
        incoming_terms={
            "latency_ms_max": 500,
            "reliability_min": 0.95,
            "privacy_level": "standard",
        },
    )
    assert decision_1.phase == NegotiationPhase.COUNTER.value
    assert "counter_terms" in decision_1.payload

    # Counter terms accepted in second round: should commit.
    decision_2 = runtime.decide_response(
        context=context,
        local_policy=local_policy,
        incoming_terms=decision_1.payload["counter_terms"],
    )
    assert decision_2.phase == NegotiationPhase.COMMIT.value
