"""MVP signature utilities for negotiation envelope verification."""

from __future__ import annotations

import base64
import hashlib
import hmac

from protocol.envelope import NegotiationEnvelope


def _sign_bytes(data: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), data, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii")


def sign_envelope(envelope: NegotiationEnvelope, secret: str) -> NegotiationEnvelope:
    """Populate and return envelope signature."""
    envelope.signature = _sign_bytes(envelope.signable_bytes(), secret)
    return envelope


def verify_envelope_signature(envelope: NegotiationEnvelope, secret: str) -> bool:
    """Validate signature on an envelope."""
    expected = _sign_bytes(envelope.signable_bytes(), secret)
    return hmac.compare_digest(expected, envelope.signature)
