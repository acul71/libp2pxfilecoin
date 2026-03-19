from __future__ import annotations

import pytest

from protocol.envelope import NegotiationEnvelope
from protocol.negotiation_fsm import NegotiationFSM, NegotiationPhase, NegotiationTimeout
from security.replay_guard import ReplayGuard


def test_ttl_timeout_is_detected() -> None:
    envelope = NegotiationEnvelope(
        protocol_id="/arena/negotiation/1.0.0",
        phase=NegotiationPhase.PROPOSE.value,
        sender_peer_id="agent-a",
        payload={},
        timestamp_ms=1_000,
        ttl_ms=100,
    )
    guard = ReplayGuard()
    assert guard.validate(envelope, now_ms=1_500) == "TIMEOUT"


def test_fsm_timeout_transitions_to_abort() -> None:
    fsm = NegotiationFSM(timeout_ms=100)
    trace_id = "trace-timeout"
    fsm.apply(trace_id, NegotiationPhase.HELLO, now_ms=0)
    with pytest.raises(NegotiationTimeout):
        fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=200)

    session = fsm.get_session(trace_id)
    assert session is not None
    assert session.phase is NegotiationPhase.ABORT
