"""Protocol generation helper for AI-agent runtime."""

from __future__ import annotations

from .models import PolicyConstraints


class ProtocolGenerator:
    """Generate deterministic protocol payload templates."""

    def generate_terms(self, constraints: PolicyConstraints) -> dict[str, object]:
        return {
            "latency_ms_max": constraints.latency_ms_max,
            "reliability_min": constraints.reliability_min,
            "privacy_level": constraints.privacy_level,
            "allow_counter": constraints.allow_counter,
            "extensions": constraints.additional_constraints,
        }

    def agreement_hash_material(
        self, proposed_terms: dict[str, object], accepted_terms: dict[str, object]
    ) -> str:
        # Hashing is done elsewhere in real systems; here we keep deterministic text.
        return f"proposal={proposed_terms}|accepted={accepted_terms}"
