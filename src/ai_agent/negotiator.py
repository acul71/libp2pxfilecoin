"""Rule-based negotiator used as default AI-agent strategy."""

from __future__ import annotations

from protocol.negotiation_fsm import NegotiationPhase

from .models import AgentDecision, NegotiationContext, PolicyConstraints


class RuleBasedNegotiator:
    """Evaluate incoming terms against local policy and decide next phase."""

    def decide_for_incoming_proposal(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> AgentDecision:
        incoming_latency = int(incoming_terms.get("latency_ms_max", 999999))
        incoming_privacy = str(incoming_terms.get("privacy_level", "standard"))
        incoming_reliability = float(incoming_terms.get("reliability_min", 0.0))

        latency_ok = incoming_latency <= local_policy.latency_ms_max
        privacy_ok = (
            incoming_privacy == local_policy.privacy_level
            or local_policy.privacy_level == "standard"
        )
        reliability_ok = incoming_reliability >= local_policy.reliability_min

        if latency_ok and privacy_ok and reliability_ok:
            return AgentDecision(
                phase=NegotiationPhase.COMMIT.value,
                payload={"accept": True, "reason": "terms_satisfied"},
            )

        if not local_policy.allow_counter:
            return AgentDecision(
                phase=NegotiationPhase.ABORT.value,
                payload={"reason_code": "POLICY_DENIED"},
            )

        counter_terms = {
            "latency_ms_max": min(incoming_latency, local_policy.latency_ms_max),
            "reliability_min": max(incoming_reliability, local_policy.reliability_min),
            "privacy_level": local_policy.privacy_level,
        }
        return AgentDecision(
            phase=NegotiationPhase.COUNTER.value,
            payload={
                "counter_terms": counter_terms,
                "reason": "policy_mismatch",
                "round": context.round_index + 1,
            },
        )
