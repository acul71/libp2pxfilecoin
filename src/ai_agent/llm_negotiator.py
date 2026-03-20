"""Optional LLM-backed negotiator with strict output guardrails."""

from __future__ import annotations

import json
from typing import Any, Protocol

from protocol.negotiation_fsm import NegotiationPhase

from .models import AgentDecision, NegotiationContext, PolicyConstraints


class LLMClient(Protocol):
    """Minimal protocol for pluggable LLM clients."""

    def complete_json(self, prompt: str) -> dict[str, Any]:
        """Return structured JSON output for a prompt."""


class RuleCompatibleFallback:
    """Fallback strategy when LLM output is invalid/unavailable."""

    def decide(
        self,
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
                payload={"accept": True, "reason": "fallback_terms_satisfied"},
            )

        if not local_policy.allow_counter:
            return AgentDecision(
                phase=NegotiationPhase.ABORT.value,
                payload={"reason_code": "POLICY_DENIED"},
            )

        return AgentDecision(
            phase=NegotiationPhase.COUNTER.value,
            payload={
                "counter_terms": {
                    "latency_ms_max": local_policy.latency_ms_max,
                    "reliability_min": local_policy.reliability_min,
                    "privacy_level": local_policy.privacy_level,
                },
                "reason": "fallback_policy_mismatch",
            },
        )


class LLMNegotiator:
    """Negotiator that asks an LLM for a decision and validates it strictly."""

    def __init__(
        self,
        llm_client: LLMClient,
        *,
        deterministic_fallback: bool = True,
        strict_output_contract: bool = True,
    ) -> None:
        self.llm_client = llm_client
        self.fallback = RuleCompatibleFallback()
        self.deterministic_fallback = deterministic_fallback
        self.strict_output_contract = strict_output_contract

    def decide_for_incoming_proposal(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> AgentDecision:
        prompt = self._build_prompt(context, local_policy, incoming_terms)
        try:
            raw = self.llm_client.complete_json(prompt)
            validated = self._validate_model_output(raw, local_policy)
            if validated is not None:
                return validated
        except Exception:
            pass
        fallback = self.fallback.decide(local_policy, incoming_terms)
        if self.deterministic_fallback:
            fallback.payload["decision_source"] = "deterministic_fallback"
        return fallback

    def _build_prompt(
        self,
        context: NegotiationContext,
        local_policy: PolicyConstraints,
        incoming_terms: dict[str, object],
    ) -> str:
        instruction = {
            "task": "Choose one decision: COUNTER, COMMIT, ABORT",
            "constraints": {
                "must_return_json": True,
                "allowed_phases": ["COUNTER", "COMMIT", "ABORT"],
                "for_counter_include": ["counter_terms"],
            },
            "context": {
                "trace_id": context.trace_id,
                "round_index": context.round_index,
                "local_agent_id": context.local_agent_id,
                "remote_agent_id": context.remote_agent_id,
                "local_policy": {
                    "latency_ms_max": local_policy.latency_ms_max,
                    "reliability_min": local_policy.reliability_min,
                    "privacy_level": local_policy.privacy_level,
                    "allow_counter": local_policy.allow_counter,
                },
                "incoming_terms": incoming_terms,
            },
            "output_schema": {
                "phase": "COUNTER|COMMIT|ABORT",
                "payload": "object",
            },
        }
        return json.dumps(instruction, separators=(",", ":"))

    def _validate_model_output(
        self, raw: dict[str, Any], local_policy: PolicyConstraints
    ) -> AgentDecision | None:
        phase = str(raw.get("phase", "")).upper()
        payload = raw.get("payload", {})
        if phase not in {
            NegotiationPhase.COUNTER.value,
            NegotiationPhase.COMMIT.value,
            NegotiationPhase.ABORT.value,
        }:
            return None
        if not isinstance(payload, dict):
            return None
        if self.strict_output_contract and set(raw.keys()) - {"phase", "payload"}:
            return None

        # Guardrail: if model requests COUNTER but policy forbids countering, convert to ABORT.
        if phase == NegotiationPhase.COUNTER.value and not local_policy.allow_counter:
            return AgentDecision(
                phase=NegotiationPhase.ABORT.value,
                payload={"reason_code": "POLICY_DENIED"},
            )

        if phase == NegotiationPhase.COUNTER.value:
            counter_terms = payload.get("counter_terms")
            if not isinstance(counter_terms, dict):
                return None
            # Guardrail: never relax below local policy minima/maxima.
            safe_terms = {
                "latency_ms_max": min(
                    int(counter_terms.get("latency_ms_max", local_policy.latency_ms_max)),
                    local_policy.latency_ms_max,
                ),
                "reliability_min": max(
                    float(
                        counter_terms.get(
                            "reliability_min", local_policy.reliability_min
                        )
                    ),
                    local_policy.reliability_min,
                ),
                "privacy_level": local_policy.privacy_level,
            }
            return AgentDecision(
                phase=NegotiationPhase.COUNTER.value,
                payload={"counter_terms": safe_terms, "reason": "llm_counter"},
            )

        if phase == NegotiationPhase.ABORT.value:
            reason = str(payload.get("reason_code", "POLICY_DENIED"))
            return AgentDecision(
                phase=NegotiationPhase.ABORT.value,
                payload={"reason_code": reason},
            )

        return AgentDecision(
            phase=NegotiationPhase.COMMIT.value,
            payload={"accept": True, "reason": "llm_commit"},
        )
