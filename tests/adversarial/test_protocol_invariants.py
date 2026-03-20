from __future__ import annotations

from ai_agent.invariants import ProtocolInvariantChecker
from ai_agent.models import PolicyConstraints


def test_invariant_rejects_missing_required_terms() -> None:
    checker = ProtocolInvariantChecker()
    result = checker.validate_terms(
        {"latency_ms_max": 500},
        PolicyConstraints(),
        phase="PROPOSE",
    )
    assert result.ok is False
    assert result.code == "INVALID_SCHEMA"


def test_invariant_rejects_commit_weaker_than_policy() -> None:
    checker = ProtocolInvariantChecker()
    policy = PolicyConstraints(latency_ms_max=450, reliability_min=0.97, privacy_level="high")
    result = checker.validate_terms(
        {"latency_ms_max": 500, "reliability_min": 0.95, "privacy_level": "standard"},
        policy,
        phase="COMMIT",
    )
    assert result.ok is False
    assert result.code == "POLICY_DENIED"
