from __future__ import annotations

from protocol.envelope import NegotiationEnvelope
from protocol.negotiation_fsm import NegotiationPhase
from security.replay_guard import ReplayGuard
from security.signature import sign_envelope


def test_replay_message_is_detected() -> None:
    envelope = NegotiationEnvelope(
        protocol_id="/arena/negotiation/1.0.0",
        phase=NegotiationPhase.HELLO.value,
        sender_peer_id="agent-a",
        payload={"hello": "world"},
        timestamp_ms=10_000,
        ttl_ms=5_000,
        msg_id="fixed-msg-id",
    )
    sign_envelope(envelope, "secret")

    guard = ReplayGuard()
    assert guard.validate(envelope, now_ms=11_000) is None
    assert guard.validate(envelope, now_ms=11_100) == "REPLAY_DETECTED"
