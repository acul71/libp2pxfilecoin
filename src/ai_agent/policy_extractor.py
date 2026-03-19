"""Policy extraction from natural-language intents."""

from __future__ import annotations

import re

from .models import PolicyConstraints


class PolicyExtractor:
    """Convert free-text intent into normalized policy constraints."""

    _latency_pattern = re.compile(r"(\d{2,5})\s*ms", re.IGNORECASE)
    _reliability_pattern = re.compile(r"(\d{1,3})\s*%", re.IGNORECASE)

    def extract(self, intent: str) -> PolicyConstraints:
        intent_lower = intent.lower()
        constraints = PolicyConstraints()

        latency_match = self._latency_pattern.search(intent_lower)
        if latency_match:
            constraints.latency_ms_max = int(latency_match.group(1))

        reliability_match = self._reliability_pattern.search(intent_lower)
        if reliability_match:
            raw = int(reliability_match.group(1))
            constraints.reliability_min = max(0.0, min(1.0, raw / 100.0))

        if "private" in intent_lower or "confidential" in intent_lower:
            constraints.privacy_level = "high"
        elif "public" in intent_lower:
            constraints.privacy_level = "low"

        if "no counter" in intent_lower or "no negotiation" in intent_lower:
            constraints.allow_counter = False

        # Minimal extensibility point for structured tags in prompt.
        if "must-audit" in intent_lower:
            constraints.additional_constraints["must_audit"] = True

        return constraints
