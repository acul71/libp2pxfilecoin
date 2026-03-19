from __future__ import annotations

from protocol.envelope import NegotiationEnvelope
from protocol.negotiation_fsm import NegotiationPhase
from security.signature import sign_envelope, verify_envelope_signature


def test_invalid_signature_is_rejected() -> None:
    envelope = NegotiationEnvelope(
        protocol_id="/arena/negotiation/1.0.0",
        phase=NegotiationPhase.PROPOSE.value,
        sender_peer_id="agent-malicious",
        payload={"offer": "tampered"},
        timestamp_ms=10_000,
    )
    sign_envelope(envelope, "valid-secret")

    # Tamper after signing.
    envelope.payload["offer"] = "changed-after-signing"
    assert not verify_envelope_signature(envelope, "valid-secret")
