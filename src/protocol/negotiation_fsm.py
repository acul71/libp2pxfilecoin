"""Finite-state machine for negotiation protocol transitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import time


class NegotiationPhase(StrEnum):
    HELLO = "HELLO"
    PROPOSE = "PROPOSE"
    COUNTER = "COUNTER"
    COMMIT = "COMMIT"
    ABORT = "ABORT"


class InvalidPhaseTransition(ValueError):
    """Raised when an illegal phase transition is attempted."""


class NegotiationTimeout(TimeoutError):
    """Raised when session exceeded timeout window."""


ALLOWED_TRANSITIONS: dict[NegotiationPhase, set[NegotiationPhase]] = {
    NegotiationPhase.HELLO: {NegotiationPhase.PROPOSE, NegotiationPhase.ABORT},
    NegotiationPhase.PROPOSE: {
        NegotiationPhase.COUNTER,
        NegotiationPhase.COMMIT,
        NegotiationPhase.ABORT,
    },
    NegotiationPhase.COUNTER: {NegotiationPhase.PROPOSE, NegotiationPhase.ABORT},
    NegotiationPhase.COMMIT: set(),
    NegotiationPhase.ABORT: set(),
}


@dataclass(slots=True)
class NegotiationSession:
    trace_id: str
    phase: NegotiationPhase
    started_ms: int
    updated_ms: int
    history: list[str] = field(default_factory=list)


class NegotiationFSM:
    """Track negotiation state per trace."""

    def __init__(self, timeout_ms: int = 15_000) -> None:
        self.timeout_ms = timeout_ms
        self.sessions: dict[str, NegotiationSession] = {}

    def apply(
        self,
        trace_id: str,
        next_phase: NegotiationPhase | str,
        now_ms: int | None = None,
    ) -> NegotiationSession:
        """Apply phase transition, validating timeout and flow ordering."""
        now = now_ms if now_ms is not None else int(time.time() * 1000)
        phase = (
            next_phase
            if isinstance(next_phase, NegotiationPhase)
            else NegotiationPhase(next_phase)
        )

        session = self.sessions.get(trace_id)
        if session is None:
            if phase is not NegotiationPhase.HELLO:
                raise InvalidPhaseTransition(
                    f"Session {trace_id} must start with HELLO, got {phase.value}"
                )
            session = NegotiationSession(
                trace_id=trace_id,
                phase=NegotiationPhase.HELLO,
                started_ms=now,
                updated_ms=now,
                history=[NegotiationPhase.HELLO.value],
            )
            self.sessions[trace_id] = session
            return session

        if session.phase in (NegotiationPhase.COMMIT, NegotiationPhase.ABORT):
            raise InvalidPhaseTransition(
                f"Session {trace_id} already closed in {session.phase.value}"
            )

        if now - session.updated_ms > self.timeout_ms:
            session.phase = NegotiationPhase.ABORT
            session.updated_ms = now
            session.history.append(NegotiationPhase.ABORT.value)
            raise NegotiationTimeout(
                f"Session {trace_id} timed out after {self.timeout_ms}ms"
            )

        if phase not in ALLOWED_TRANSITIONS[session.phase]:
            raise InvalidPhaseTransition(
                f"Illegal transition: {session.phase.value} -> {phase.value}"
            )

        session.phase = phase
        session.updated_ms = now
        session.history.append(phase.value)
        return session

    def get_session(self, trace_id: str) -> NegotiationSession | None:
        """Return current session state if present."""
        return self.sessions.get(trace_id)
