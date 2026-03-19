"""Runtime composition for AI-agent decisions over negotiation protocol."""

from __future__ import annotations

from .models import AgentDecision, NegotiationContext, PolicyConstraints
from .negotiator import RuleBasedNegotiator
from .policy_extractor import PolicyExtractor
from .protocol_generator import ProtocolGenerator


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
        negotiator: RuleBasedNegotiator | None = None,
    ) -> None:
        self.policy_extractor = policy_extractor or PolicyExtractor()
        self.protocol_generator = protocol_generator or ProtocolGenerator()
        self.negotiator = negotiator or RuleBasedNegotiator()

    def build_policy(self, intent: str) -> PolicyConstraints:
        return self.policy_extractor.extract(intent)

    def build_initial_proposal(self, policy: PolicyConstraints) -> dict[str, object]:
        return self.protocol_generator.generate_terms(policy)

    def decide_response(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> AgentDecision:
        return self.negotiator.decide_for_incoming_proposal(
            context=context,
            local_policy=local_policy,
            incoming_terms=incoming_terms,
        )
