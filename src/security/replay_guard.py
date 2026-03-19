"""Replay and TTL checks for negotiation envelopes."""

from __future__ import annotations

import time

from protocol.envelope import NegotiationEnvelope


class ReplayGuard:
    """In-memory replay cache with envelope TTL validation."""

    def __init__(self) -> None:
        self._seen: dict[str, int] = {}

    def validate(self, envelope: NegotiationEnvelope, now_ms: int | None = None) -> str | None:
        """
        Validate replay/expiry.

        Returns:
            None if valid, otherwise error code (`TIMEOUT` or `REPLAY_DETECTED`).
        """
        now = now_ms if now_ms is not None else int(time.time() * 1000)
        self._prune(now)

        expires_at = envelope.timestamp_ms + envelope.ttl_ms
        if now > expires_at:
            return "TIMEOUT"

        if envelope.msg_id in self._seen:
            return "REPLAY_DETECTED"

        self._seen[envelope.msg_id] = expires_at
        return None

    def _prune(self, now_ms: int) -> None:
        expired = [msg_id for msg_id, expires in self._seen.items() if expires < now_ms]
        for msg_id in expired:
            del self._seen[msg_id]
