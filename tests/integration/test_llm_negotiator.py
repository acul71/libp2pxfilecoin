from __future__ import annotations

from ai_agent.llm_client import MockLLMClient
from ai_agent.llm_negotiator import LLMNegotiator
from ai_agent.models import NegotiationContext, PolicyConstraints
from protocol.negotiation_fsm import NegotiationPhase


def test_llm_negotiator_commit_when_terms_satisfy_policy() -> None:
    negotiator = LLMNegotiator(llm_client=MockLLMClient())
    decision = negotiator.decide_for_incoming_proposal(
        context=NegotiationContext(
            trace_id="trace-llm-1",
            local_agent_id="a",
            remote_agent_id="b",
        ),
        local_policy=PolicyConstraints(
            latency_ms_max=500, reliability_min=0.95, privacy_level="high"
        ),
        incoming_terms={
            "latency_ms_max": 450,
            "reliability_min": 0.97,
            "privacy_level": "high",
        },
    )
    assert decision.phase == NegotiationPhase.COMMIT.value


def test_llm_negotiator_counter_with_guardrails() -> None:
    negotiator = LLMNegotiator(llm_client=MockLLMClient())
    decision = negotiator.decide_for_incoming_proposal(
        context=NegotiationContext(
            trace_id="trace-llm-2",
            local_agent_id="a",
            remote_agent_id="b",
        ),
        local_policy=PolicyConstraints(
            latency_ms_max=450, reliability_min=0.97, privacy_level="high"
        ),
        incoming_terms={
            "latency_ms_max": 900,
            "reliability_min": 0.40,
            "privacy_level": "low",
        },
    )
    assert decision.phase == NegotiationPhase.COUNTER.value
    terms = decision.payload["counter_terms"]
    assert int(terms["latency_ms_max"]) <= 450
    assert float(terms["reliability_min"]) >= 0.97
    assert terms["privacy_level"] == "high"
