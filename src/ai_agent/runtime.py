"""Runtime composition for AI-agent decisions over negotiation protocol."""

from __future__ import annotations

from typing import Protocol

from .agentic_loop import AgenticLoop
from .memory import JsonlMemoryStore
from .models import AgentDecision, NegotiationContext, PolicyConstraints
from .negotiator import RuleBasedNegotiator
from .policy_extractor import PolicyExtractor
from .protocol_generator import ProtocolGenerator


class NegotiatorProtocol(Protocol):
    def decide_for_incoming_proposal(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> AgentDecision: ...


class AINegotiationRuntime:
    """
    High-level runtime that:
    - extracts policy from intent,
    - generates proposal terms,
    - decides response to incoming terms.
    """

    def __init__(
        self,
        policy_extractor: PolicyExtractor | None = None,
        protocol_generator: ProtocolGenerator | None = None,
        negotiator: NegotiatorProtocol | None = None,
        *,
        agentic_loop_enabled: bool = False,
        memory_store: JsonlMemoryStore | None = None,
    ) -> None:
        self.policy_extractor = policy_extractor or PolicyExtractor()
        self.protocol_generator = protocol_generator or ProtocolGenerator()
        self.negotiator = negotiator or RuleBasedNegotiator()
        self.memory_store = memory_store or JsonlMemoryStore()
        self.agentic_loop = (
            AgenticLoop(self.memory_store) if agentic_loop_enabled else None
        )

    def build_policy(self, intent: str) -> PolicyConstraints:
        return self.policy_extractor.extract(intent)

    def build_initial_proposal(
        self,
        policy: PolicyConstraints,
        *,
        intent: str = "",
        trace_id: str = "",
        agent_id: str = "",
    ) -> dict[str, object]:
        terms = self.protocol_generator.generate_terms(policy)
        if self.agentic_loop and trace_id and agent_id:
            self.agentic_loop.build_plan(trace_id=trace_id, goal=intent, agent_id=agent_id)
            return self.agentic_loop.inject_memory_hints(agent_id=agent_id, terms=terms)
        return terms

    def decide_response(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> AgentDecision:
        decision = self.negotiator.decide_for_incoming_proposal(
            context=context,
            local_policy=local_policy,
            incoming_terms=incoming_terms,
        )
        if self.agentic_loop:
            self.agentic_loop.reflect(
                trace_id=context.trace_id,
                agent_id=context.local_agent_id,
                decision=decision,
                local_policy=local_policy,
            )
        return decision
