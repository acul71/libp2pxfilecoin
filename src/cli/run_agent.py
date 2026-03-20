"""Run local or real libp2p negotiation demo flows."""

from __future__ import annotations

import argparse
import contextlib
import json
import time
from typing import Any

from ai_agent.runtime import AINegotiationRuntime
from ai_agent.models import NegotiationContext
from agent.node import ArenaNode, NEGOTIATION_PROTOCOL_ID
from metrics.collector import MetricsCollector
from protocol.codes import (
    CODE_INVALID_PHASE,
    CODE_POLICY_DENIED,
    CODE_INVALID_SIG,
    CODE_REPLAY_DETECTED,
    CODE_TIMEOUT,
)
from protocol.envelope import NegotiationEnvelope
from protocol.negotiation_fsm import (
    InvalidPhaseTransition,
    NegotiationFSM,
    NegotiationPhase,
    NegotiationTimeout,
)
from security.replay_guard import ReplayGuard
from security.signature import sign_envelope, verify_envelope_signature
import trio

try:
    import multiaddr  # type: ignore
    from libp2p.peer.peerinfo import info_from_p2p_addr  # type: ignore

    PY_LIBP2P_AVAILABLE = True
except ImportError:
    PY_LIBP2P_AVAILABLE = False
    multiaddr = None
    info_from_p2p_addr = None


def _now_ms() -> int:
    return int(time.time() * 1000)


async def _read_exact(stream: Any, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = await stream.read(size - len(data))
        if not chunk:
            raise RuntimeError("Unexpected EOF while reading stream frame.")
        data += chunk
    return data


async def _write_envelope(stream: Any, envelope: NegotiationEnvelope, secret: str) -> None:
    sign_envelope(envelope, secret)
    payload = json.dumps(envelope.to_dict(), separators=(",", ":")).encode("utf-8")
    header = len(payload).to_bytes(4, "big")
    await stream.write(header + payload)


async def _read_envelope(stream: Any) -> NegotiationEnvelope:
    header = await _read_exact(stream, 4)
    length = int.from_bytes(header, "big")
    payload = await _read_exact(stream, length)
    return NegotiationEnvelope.from_dict(json.loads(payload.decode("utf-8")))


def run_demo(include_counter: bool = False, output_trace: str | None = None) -> dict[str, Any]:
    """Run a deterministic local negotiation simulation."""
    now = int(time.time() * 1000)
    trace_id = "demo-trace"
    secret = "demo-shared-secret"

    fsm = NegotiationFSM(timeout_ms=15_000)
    replay = ReplayGuard()
    metrics = MetricsCollector()

    metrics.record_start(trace_id, now)

    phases = [NegotiationPhase.HELLO, NegotiationPhase.PROPOSE]
    if include_counter:
        phases.extend([NegotiationPhase.COUNTER, NegotiationPhase.PROPOSE])
    phases.append(NegotiationPhase.COMMIT)

    for idx, phase in enumerate(phases):
        envelope = NegotiationEnvelope(
            protocol_id="/arena/negotiation/1.0.0",
            phase=phase.value,
            sender_peer_id="agent-a" if idx % 2 == 0 else "agent-b",
            payload={"step": idx + 1},
            trace_id=trace_id,
            msg_id=f"msg-{idx + 1}",
            timestamp_ms=now + idx * 100,
            ttl_ms=15_000,
        )
        sign_envelope(envelope, secret)

        if not verify_envelope_signature(envelope, secret):
            metrics.record_abort(trace_id, envelope.timestamp_ms, CODE_INVALID_SIG)
            break
        replay_error = replay.validate(envelope, now_ms=envelope.timestamp_ms)
        if replay_error is not None:
            metrics.record_abort(trace_id, envelope.timestamp_ms, replay_error)
            break
        try:
            fsm.apply(trace_id, phase, now_ms=envelope.timestamp_ms)
        except InvalidPhaseTransition:
            metrics.record_abort(trace_id, envelope.timestamp_ms, "INVALID_PHASE")
            break

        metrics.record_phase(trace_id, phase.value, envelope.timestamp_ms)

    session = fsm.get_session(trace_id)
    if session and session.phase is NegotiationPhase.COMMIT:
        metrics.record_commit(trace_id, session.updated_ms)

    if output_trace:
        metrics.export_trace(trace_id, output_trace)

    return metrics.summary()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Negotiation MVP demo runner")
    parser.add_argument(
        "mode",
        nargs="?",
        choices=["local", "server", "client"],
        default="local",
        help="Run local simulation or live libp2p server/client mode",
    )
    parser.add_argument(
        "--counter",
        action="store_true",
        help="Include COUNTER -> PROPOSE loop before COMMIT",
    )
    parser.add_argument(
        "--output-trace",
        type=str,
        default=None,
        help="Optional JSON file path for trace export",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=9000,
        help="Server listen port for live mode",
    )
    parser.add_argument(
        "--destination",
        type=str,
        default="",
        help="Destination multiaddr for client live mode",
    )
    parser.add_argument(
        "--write-addr",
        type=str,
        default="",
        help="Optional file path where server writes its full multiaddr",
    )
    parser.add_argument(
        "--secret",
        type=str,
        default="demo-shared-secret",
        help="Shared secret for HMAC signature in demo",
    )
    parser.add_argument(
        "--intent",
        type=str,
        default="Need private low-latency exchange under 500ms with 95% reliability",
        help="Natural-language intent used by AI agent runtime to derive terms",
    )
    parser.add_argument(
        "--server-intent",
        type=str,
        default="Need private low-latency exchange under 450ms with 97% reliability",
        help="Natural-language server-side intent for AI response policy",
    )
    return parser


def _validate_incoming(
    envelope: NegotiationEnvelope,
    secret: str,
    replay: ReplayGuard,
    fsm: NegotiationFSM,
    metrics: MetricsCollector,
) -> str | None:
    if not verify_envelope_signature(envelope, secret):
        return CODE_INVALID_SIG

    replay_error = replay.validate(envelope, now_ms=envelope.timestamp_ms)
    if replay_error:
        if replay_error == "REPLAY_DETECTED":
            return CODE_REPLAY_DETECTED
        if replay_error == "TIMEOUT":
            return CODE_TIMEOUT
        return replay_error

    try:
        fsm.apply(envelope.trace_id, envelope.phase, now_ms=envelope.timestamp_ms)
    except InvalidPhaseTransition:
        return CODE_INVALID_PHASE
    except NegotiationTimeout:
        return CODE_TIMEOUT

    metrics.record_phase(envelope.trace_id, envelope.phase, envelope.timestamp_ms)
    return None


async def _send_abort(stream: Any, trace_id: str, sender_peer_id: str, secret: str, reason_code: str) -> None:
    abort = NegotiationEnvelope(
        protocol_id=NEGOTIATION_PROTOCOL_ID,
        phase=NegotiationPhase.ABORT.value,
        sender_peer_id=sender_peer_id,
        payload={"reason_code": reason_code},
        trace_id=trace_id,
        timestamp_ms=_now_ms(),
    )
    await _write_envelope(stream, abort, secret)


def _raise_if_abort(envelope: NegotiationEnvelope) -> None:
    if envelope.phase == NegotiationPhase.ABORT.value:
        reason = envelope.payload.get("reason_code", "UNKNOWN")
        raise RuntimeError(f"Negotiation aborted by peer: {reason}")


async def run_server(
    port: int,
    include_counter: bool,
    secret: str,
    output_trace: str | None,
    write_addr: str | None,
    intent: str = "Need private low-latency exchange under 450ms with 97% reliability",
    max_sessions: int = 1,
    verbose: bool = True,
) -> None:
    if not PY_LIBP2P_AVAILABLE:
        raise RuntimeError("py-libp2p is required for live server mode.")

    node = ArenaNode()
    done = trio.Event()
    metrics = MetricsCollector()
    fsm = NegotiationFSM(timeout_ms=15_000)
    replay = ReplayGuard()
    ai_runtime = AINegotiationRuntime()
    server_policy = ai_runtime.build_policy(intent)
    completed_sessions = 0

    async def handler(stream: Any) -> None:
        nonlocal completed_sessions
        trace_id = ""
        sent_terminal_message = False
        try:
            hello = await _read_envelope(stream)
            trace_id = hello.trace_id
            metrics.record_start(trace_id, hello.timestamp_ms)

            error = _validate_incoming(hello, secret, replay, fsm, metrics)
            if error:
                metrics.record_abort(trace_id, _now_ms(), error)
                await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                sent_terminal_message = True
                return

            ack = NegotiationEnvelope(
                protocol_id=NEGOTIATION_PROTOCOL_ID,
                phase=NegotiationPhase.HELLO.value,
                sender_peer_id=node.peer_id(),
                payload={"ack": True},
                trace_id=trace_id,
                timestamp_ms=_now_ms(),
            )
            await _write_envelope(stream, ack, secret)

            propose = await _read_envelope(stream)
            error = _validate_incoming(propose, secret, replay, fsm, metrics)
            if error:
                metrics.record_abort(trace_id, _now_ms(), error)
                await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                sent_terminal_message = True
                return

            incoming_terms = dict(propose.payload.get("terms", {}))
            decision = ai_runtime.decide_response(
                context=NegotiationContext(
                    trace_id=trace_id,
                    local_agent_id=node.peer_id(),
                    remote_agent_id=propose.sender_peer_id,
                    round_index=0,
                ),
                local_policy=server_policy,
                incoming_terms=incoming_terms,
            )
            if decision.phase == NegotiationPhase.ABORT.value:
                reason = str(decision.payload.get("reason_code", CODE_POLICY_DENIED))
                metrics.record_abort(trace_id, _now_ms(), reason)
                await _send_abort(stream, trace_id, node.peer_id(), secret, reason)
                sent_terminal_message = True
                return

            if decision.phase == NegotiationPhase.COUNTER.value and include_counter:
                counter = NegotiationEnvelope(
                    protocol_id=NEGOTIATION_PROTOCOL_ID,
                    phase=NegotiationPhase.COUNTER.value,
                    sender_peer_id=node.peer_id(),
                    payload=decision.payload,
                    trace_id=trace_id,
                    timestamp_ms=_now_ms(),
                )
                # Move server FSM forward with outgoing counter.
                fsm.apply(trace_id, NegotiationPhase.COUNTER, now_ms=counter.timestamp_ms)
                metrics.record_phase(trace_id, NegotiationPhase.COUNTER.value, counter.timestamp_ms)
                await _write_envelope(stream, counter, secret)

                second_propose = await _read_envelope(stream)
                error = _validate_incoming(second_propose, secret, replay, fsm, metrics)
                if error:
                    metrics.record_abort(trace_id, _now_ms(), error)
                    await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                    sent_terminal_message = True
                    return

                second_decision = ai_runtime.decide_response(
                    context=NegotiationContext(
                        trace_id=trace_id,
                        local_agent_id=node.peer_id(),
                        remote_agent_id=second_propose.sender_peer_id,
                        round_index=1,
                    ),
                    local_policy=server_policy,
                    incoming_terms=dict(second_propose.payload.get("terms", {})),
                )
                if second_decision.phase != NegotiationPhase.COMMIT.value:
                    metrics.record_abort(trace_id, _now_ms(), CODE_POLICY_DENIED)
                    await _send_abort(
                        stream, trace_id, node.peer_id(), secret, CODE_POLICY_DENIED
                    )
                    sent_terminal_message = True
                    return
            elif decision.phase == NegotiationPhase.COUNTER.value and not include_counter:
                metrics.record_abort(trace_id, _now_ms(), CODE_POLICY_DENIED)
                await _send_abort(stream, trace_id, node.peer_id(), secret, CODE_POLICY_DENIED)
                sent_terminal_message = True
                return

            commit = await _read_envelope(stream)
            error = _validate_incoming(commit, secret, replay, fsm, metrics)
            if error:
                metrics.record_abort(trace_id, _now_ms(), error)
                await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                sent_terminal_message = True
                return

            commit_ack = NegotiationEnvelope(
                protocol_id=NEGOTIATION_PROTOCOL_ID,
                phase=NegotiationPhase.COMMIT.value,
                sender_peer_id=node.peer_id(),
                payload={"ack": True},
                trace_id=trace_id,
                timestamp_ms=_now_ms(),
            )
            await _write_envelope(stream, commit_ack, secret)
            sent_terminal_message = True
            metrics.record_commit(trace_id, _now_ms())
        finally:
            with contextlib.suppress(Exception):
                if sent_terminal_message:
                    # Give the remote peer a short window to read terminal envelope
                    # before stream teardown.
                    await trio.sleep(0.05)
                await stream.close()
            if trace_id and output_trace:
                if max_sessions <= 1:
                    metrics.export_trace(trace_id, output_trace)
                else:
                    suffix = trace_id.replace("/", "_")
                    output_path = f"{output_trace}.{suffix}.json"
                    metrics.export_trace(trace_id, output_path)
            if verbose:
                print(json.dumps(metrics.summary(), indent=2))
            completed_sessions += 1
            if completed_sessions >= max_sessions:
                done.set()

    node.register_negotiation_stream_handler(handler)
    listen = [f"/ip4/127.0.0.1/tcp/{port}"]
    await node.start(listen)
    try:
        addrs = node.get_addrs()
        if not addrs:
            raise RuntimeError("No server addresses were exposed by host.")
        server_addr = addrs[0]
        if verbose:
            print(f"Server listening on: {server_addr}")
        if write_addr:
            with open(write_addr, "w", encoding="utf-8") as fp:
                fp.write(server_addr)
        await done.wait()
    finally:
        await node.stop()


async def run_client(
    destination: str,
    include_counter: bool,
    secret: str,
    output_trace: str | None,
    intent: str = "Need private low-latency exchange under 500ms with 95% reliability",
    trace_id: str | None = None,
    verbose: bool = True,
    phase_delay_s: float = 0.0,
) -> None:
    if not PY_LIBP2P_AVAILABLE or multiaddr is None or info_from_p2p_addr is None:
        raise RuntimeError("py-libp2p is required for live client mode.")
    if not destination:
        raise ValueError("--destination is required for client mode")

    node = ArenaNode()
    metrics = MetricsCollector()
    fsm = NegotiationFSM(timeout_ms=15_000)
    ai_runtime = AINegotiationRuntime()
    local_policy = ai_runtime.build_policy(intent)
    initial_terms = ai_runtime.build_initial_proposal(local_policy)

    await node.start([])
    try:
        info = info_from_p2p_addr(multiaddr.Multiaddr(destination))
        await node.connect(destination)
        stream = await node.open_stream(info.peer_id, [NEGOTIATION_PROTOCOL_ID])
        if trace_id is None:
            trace_id = f"live-{_now_ms()}-{node.peer_id()[:8]}"
        metrics.record_start(trace_id, _now_ms())

        hello = NegotiationEnvelope(
            protocol_id=NEGOTIATION_PROTOCOL_ID,
            phase=NegotiationPhase.HELLO.value,
            sender_peer_id=node.peer_id(),
            payload={"capabilities": ["negotiate-v1"]},
            trace_id=trace_id,
            timestamp_ms=_now_ms(),
        )
        await _write_envelope(stream, hello, secret)
        fsm.apply(trace_id, NegotiationPhase.HELLO, now_ms=hello.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.HELLO.value, hello.timestamp_ms)

        hello_ack = await _read_envelope(stream)
        _raise_if_abort(hello_ack)
        if not verify_envelope_signature(hello_ack, secret):
            raise RuntimeError("Server HELLO_ACK signature is invalid.")

        if phase_delay_s > 0:
            await trio.sleep(phase_delay_s)

        propose = NegotiationEnvelope(
            protocol_id=NEGOTIATION_PROTOCOL_ID,
            phase=NegotiationPhase.PROPOSE.value,
            sender_peer_id=node.peer_id(),
            payload={"terms": initial_terms, "intent": intent},
            trace_id=trace_id,
            timestamp_ms=_now_ms(),
        )
        await _write_envelope(stream, propose, secret)
        fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=propose.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.PROPOSE.value, propose.timestamp_ms)

        if include_counter:
            counter = await _read_envelope(stream)
            _raise_if_abort(counter)
            if counter.phase != NegotiationPhase.COUNTER.value:
                raise RuntimeError(f"Expected COUNTER, got {counter.phase}")
            if not verify_envelope_signature(counter, secret):
                raise RuntimeError("Server COUNTER signature is invalid.")
            fsm.apply(trace_id, NegotiationPhase.COUNTER, now_ms=counter.timestamp_ms)
            metrics.record_phase(trace_id, NegotiationPhase.COUNTER.value, counter.timestamp_ms)

            if phase_delay_s > 0:
                await trio.sleep(phase_delay_s)

            second_propose = NegotiationEnvelope(
                protocol_id=NEGOTIATION_PROTOCOL_ID,
                phase=NegotiationPhase.PROPOSE.value,
                sender_peer_id=node.peer_id(),
                payload={"terms": counter.payload.get("counter_terms", initial_terms)},
                trace_id=trace_id,
                timestamp_ms=_now_ms(),
            )
            await _write_envelope(stream, second_propose, secret)
            fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=second_propose.timestamp_ms)
            metrics.record_phase(
                trace_id, NegotiationPhase.PROPOSE.value, second_propose.timestamp_ms
            )

        if phase_delay_s > 0:
            await trio.sleep(phase_delay_s)

        commit = NegotiationEnvelope(
            protocol_id=NEGOTIATION_PROTOCOL_ID,
            phase=NegotiationPhase.COMMIT.value,
            sender_peer_id=node.peer_id(),
            payload={"agreement_hash": "demo-hash-v1"},
            trace_id=trace_id,
            timestamp_ms=_now_ms(),
        )
        await _write_envelope(stream, commit, secret)
        fsm.apply(trace_id, NegotiationPhase.COMMIT, now_ms=commit.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.COMMIT.value, commit.timestamp_ms)

        commit_ack = await _read_envelope(stream)
        _raise_if_abort(commit_ack)
        if commit_ack.phase != NegotiationPhase.COMMIT.value:
            raise RuntimeError(f"Expected COMMIT ACK, got {commit_ack.phase}")
        if not verify_envelope_signature(commit_ack, secret):
            raise RuntimeError("Server COMMIT ACK signature is invalid.")

        metrics.record_commit(trace_id, _now_ms())
        if output_trace:
            metrics.export_trace(trace_id, output_trace)
        if verbose:
            print(json.dumps(metrics.summary(), indent=2))

        await stream.close()
    finally:
        await node.stop()


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.mode == "local":
        summary = run_demo(include_counter=args.counter, output_trace=args.output_trace)
        print(json.dumps(summary, indent=2))
        return
    if args.mode == "server":
        trio.run(
            run_server,
            args.port,
            args.counter,
            args.secret,
            args.output_trace,
            args.write_addr,
            args.server_intent,
        )
        return
    trio.run(
        run_client,
        args.destination,
        args.counter,
        args.secret,
        args.output_trace,
        args.intent,
    )


if __name__ == "__main__":
    main()
