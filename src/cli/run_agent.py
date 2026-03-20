"""Run local or real libp2p negotiation demo flows."""

from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
import time
from typing import Any

from ai_agent.runtime import AINegotiationRuntime
from ai_agent.invariants import ProtocolInvariantChecker, export_formal_model_artifact
from ai_agent.llm_client import LLMStudioClient, MockLLMClient, OpenAICompatibleLLMClient
from ai_agent.llm_negotiator import LLMNegotiator
from ai_agent.models import NegotiationContext
from ai_agent.memory import JsonlMemoryStore
from agent.node import ArenaNode, NEGOTIATION_PROTOCOL_ID
from execution.filecoin_adapter import (
    ExecutionRequest,
    ExecutionResult,
    FevmAdapter,
    LotusRpcAdapter,
)
from execution.lifecycle import SettlementLifecycle, SettlementProfile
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


class _MockExecutionAdapter:
    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        return ExecutionResult(
            ok=True,
            backend="mock",
            tx_id=f"mock-{request.action}",
            data={"request": request.payload},
        )


def _now_ms() -> int:
    return int(time.time() * 1000)


def _log(verbose: bool, prefix: str, message: str, log_path: str | None = None) -> None:
    line = f"[{prefix}] {message}"
    if verbose:
        print(line)
    if log_path:
        with open(log_path, "a", encoding="utf-8") as fp:
            fp.write(f"{line}\n")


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
    parser.add_argument(
        "--negotiator",
        choices=["rule", "llm"],
        default="rule",
        help="Select negotiation backend: deterministic rule or LLM-backed.",
    )
    parser.add_argument(
        "--llm-provider",
        choices=["mock", "lmstudio", "openai-compatible"],
        default="mock",
        help="LLM provider used when --negotiator llm.",
    )
    parser.add_argument(
        "--llm-base-url",
        type=str,
        default="http://localhost:1234/v1",
        help="Base URL for LM Studio/OpenAI-compatible providers.",
    )
    parser.add_argument(
        "--llm-model",
        type=str,
        default="local-model",
        help="Model name for selected LLM provider.",
    )
    parser.add_argument(
        "--llm-api-key",
        type=str,
        default="",
        help="Optional API key for OpenAI-compatible endpoint.",
    )
    parser.add_argument(
        "--llm-timeout-s",
        type=float,
        default=30.0,
        help="LLM request timeout in seconds.",
    )
    parser.add_argument(
        "--agentic-loop",
        action="store_true",
        help="Enable planner/executor/reflection loop with persistent memory.",
    )
    parser.add_argument(
        "--memory-store-path",
        type=str,
        default="artifacts/memory/agent_memory.jsonl",
        help="JSONL path for persistent agent memory.",
    )
    parser.add_argument(
        "--reproducibility-mode",
        choices=["deterministic", "balanced"],
        default="deterministic",
        help="Determinism profile for LLM fallback/output contract handling.",
    )
    parser.add_argument(
        "--formal-model-dir",
        type=str,
        default="artifacts/formal_models",
        help="Directory where transition-model artifacts are exported.",
    )
    parser.add_argument(
        "--execute-backend",
        choices=["none", "mock", "fevm", "lotus"],
        default="none",
        help="Optional post-COMMIT execution backend.",
    )
    parser.add_argument(
        "--execute-action",
        type=str,
        default="",
        help="Execution action override (e.g. chain_head, get_balance, native_transfer).",
    )
    parser.add_argument(
        "--execute-rpc-url",
        type=str,
        default="",
        help="RPC URL for FEVM/Lotus backends.",
    )
    parser.add_argument(
        "--execute-token",
        type=str,
        default="",
        help="Lotus bearer token when using Lotus backend.",
    )
    parser.add_argument(
        "--execute-private-key",
        type=str,
        default="",
        help="Private key for FEVM signed transactions.",
    )
    parser.add_argument(
        "--execute-chain-id",
        type=int,
        default=0,
        help="Optional FEVM chain id.",
    )
    parser.add_argument(
        "--execute-address",
        type=str,
        default="",
        help="Address used by get_balance action.",
    )
    parser.add_argument(
        "--execute-retries",
        type=int,
        default=0,
        help="Execution lifecycle retry attempts after failed execute phase.",
    )
    parser.add_argument(
        "--execute-timeout-s",
        type=float,
        default=15.0,
        help="Execution lifecycle timeout budget in seconds.",
    )
    parser.add_argument(
        "--execute-rollback",
        choices=["none", "compensate", "abort_only"],
        default="none",
        help="Rollback policy metadata stored in settlement profile.",
    )
    return parser


def _make_execution_adapter(
    backend: str,
    rpc_url: str = "",
    token: str = "",
    private_key: str = "",
    chain_id: int = 0,
) -> Any | None:
    if backend == "none":
        return None
    if backend == "mock":
        return _MockExecutionAdapter()
    if backend == "fevm":
        if not rpc_url:
            raise ValueError("--execute-rpc-url is required for fevm backend")
        return FevmAdapter(
            rpc_url=rpc_url,
            chain_id=chain_id if chain_id > 0 else None,
            private_key=private_key or None,
        )
    if backend == "lotus":
        if not rpc_url:
            raise ValueError("--execute-rpc-url is required for lotus backend")
        return LotusRpcAdapter(rpc_url=rpc_url, token=token or None)
    raise ValueError(f"Unknown execute backend: {backend}")


def _make_llm_client(
    provider: str,
    *,
    base_url: str,
    model: str,
    api_key: str,
    timeout_s: float,
) -> Any:
    if provider == "mock":
        return MockLLMClient()
    if provider == "lmstudio":
        return LLMStudioClient(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout_s=timeout_s,
        )
    if provider == "openai-compatible":
        return OpenAICompatibleLLMClient(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout_s=timeout_s,
        )
    raise ValueError(f"Unknown llm provider: {provider}")


def _make_execution_request(
    backend: str,
    action: str,
    agreement_hash: str,
    execute_address: str = "",
) -> ExecutionRequest:
    if action:
        req_action = action
    elif backend == "lotus":
        req_action = "chain_head"
    elif backend == "fevm":
        req_action = "get_balance"
    else:
        req_action = "mock_action"

    payload: dict[str, Any] = {"agreement_hash": agreement_hash}
    if req_action == "get_balance":
        payload["address"] = execute_address
    return ExecutionRequest(action=req_action, payload=payload)


def _build_settlement_profile(
    *,
    backend: str,
    retries: int,
    timeout_s: float,
    rollback_behavior: str,
) -> SettlementProfile:
    return SettlementProfile(
        backend=backend,
        retries=max(0, retries),
        timeout_s=max(0.1, timeout_s),
        rollback_behavior=rollback_behavior,
    )


def _execute_after_commit(
    adapter: Any | None,
    backend: str,
    action: str,
    agreement_hash: str,
    execute_address: str,
    *,
    trace_id: str = "trace-unknown",
    retries: int = 0,
    timeout_s: float = 15.0,
    rollback_behavior: str = "none",
) -> ExecutionResult | None:
    if adapter is None:
        return None
    request = _make_execution_request(
        backend=backend,
        action=action,
        agreement_hash=agreement_hash,
        execute_address=execute_address,
    )
    lifecycle = SettlementLifecycle(
        _build_settlement_profile(
            backend=backend,
            retries=retries,
            timeout_s=timeout_s,
            rollback_behavior=rollback_behavior,
        )
    )
    result = lifecycle.run(adapter=adapter, request=request, trace_id=trace_id)
    if result.execution_result is None:
        return ExecutionResult(
            ok=False,
            backend=backend,
            error=result.error or "execution lifecycle failed",
            data={"phase_results": result.phase_results, "evidence_id": result.evidence_id},
        )
    execution = result.execution_result
    execution.data = {
        **execution.data,
        "phase_results": result.phase_results,
        "evidence_id": result.evidence_id,
    }
    if not result.ok and not execution.error:
        execution.error = result.error
        execution.ok = False
    return execution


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
    execute_backend: str = "none",
    execute_action: str = "",
    execute_rpc_url: str = "",
    execute_token: str = "",
    execute_private_key: str = "",
    execute_chain_id: int = 0,
    execute_address: str = "",
    negotiator_backend: str = "rule",
    llm_provider: str = "mock",
    llm_base_url: str = "http://localhost:1234/v1",
    llm_model: str = "local-model",
    llm_api_key: str = "",
    llm_timeout_s: float = 30.0,
    agent_name: str = "server",
    agent_log_path: str | None = None,
    agentic_loop_enabled: bool = False,
    memory_store_path: str = "artifacts/memory/agent_memory.jsonl",
    reproducibility_mode: str = "deterministic",
    formal_model_dir: str = "artifacts/formal_models",
    execute_retries: int = 0,
    execute_timeout_s: float = 15.0,
    execute_rollback: str = "none",
) -> None:
    if not PY_LIBP2P_AVAILABLE:
        raise RuntimeError("py-libp2p is required for live server mode.")

    node = ArenaNode()
    done = trio.Event()
    metrics = MetricsCollector()
    fsm = NegotiationFSM(timeout_ms=15_000)
    replay = ReplayGuard()
    checker = ProtocolInvariantChecker()
    memory_store = JsonlMemoryStore(memory_store_path)
    if negotiator_backend == "llm":
        llm_client = _make_llm_client(
            llm_provider,
            base_url=llm_base_url,
            model=llm_model,
            api_key=llm_api_key,
            timeout_s=llm_timeout_s,
        )
        ai_runtime = AINegotiationRuntime(
            negotiator=LLMNegotiator(
                llm_client=llm_client,
                deterministic_fallback=(reproducibility_mode == "deterministic"),
                strict_output_contract=(reproducibility_mode == "deterministic"),
            ),
            agentic_loop_enabled=agentic_loop_enabled,
            memory_store=memory_store,
        )
    else:
        ai_runtime = AINegotiationRuntime(
            agentic_loop_enabled=agentic_loop_enabled,
            memory_store=memory_store,
        )
    server_policy = ai_runtime.build_policy(intent)
    execution_adapter = _make_execution_adapter(
        backend=execute_backend,
        rpc_url=execute_rpc_url,
        token=execute_token,
        private_key=execute_private_key,
        chain_id=execute_chain_id,
    )
    completed_sessions = 0

    async def handler(stream: Any) -> None:
        nonlocal completed_sessions
        trace_id = ""
        sent_terminal_message = False
        accepted_terms: dict[str, object] = {}
        transition_log: list[dict[str, Any]] = []
        try:
            hello = await _read_envelope(stream)
            trace_id = hello.trace_id
            transition_log.append(
                {"from": "START", "to": "HELLO", "action": "recv_hello", "guard": "signature+fsm"}
            )
            _log(
                verbose,
                agent_name,
                f"recv HELLO trace={trace_id} from={hello.sender_peer_id}",
                agent_log_path,
            )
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
            _log(verbose, agent_name, f"send HELLO_ACK trace={trace_id}", agent_log_path)
            transition_log.append(
                {"from": "HELLO", "to": "HELLO", "action": "send_hello_ack", "guard": "ok"}
            )

            propose = await _read_envelope(stream)
            _log(
                verbose,
                agent_name,
                f"recv PROPOSE trace={trace_id} terms={propose.payload.get('terms', {})}",
                agent_log_path,
            )
            error = _validate_incoming(propose, secret, replay, fsm, metrics)
            if error:
                metrics.record_abort(trace_id, _now_ms(), error)
                await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                sent_terminal_message = True
                return

            incoming_terms = dict(propose.payload.get("terms", {}))
            invariant = checker.validate_terms(
                incoming_terms,
                server_policy,
                phase=NegotiationPhase.PROPOSE.value,
            )
            if not invariant.ok:
                metrics.record_abort(trace_id, _now_ms(), invariant.code)
                await _send_abort(stream, trace_id, node.peer_id(), secret, invariant.code)
                sent_terminal_message = True
                return
            accepted_terms = incoming_terms
            transition_log.append(
                {"from": "HELLO", "to": "PROPOSE", "action": "recv_propose", "guard": "invariant_ok"}
            )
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
                _log(
                    verbose,
                    agent_name,
                    f"decision ABORT trace={trace_id} reason={reason}",
                    agent_log_path,
                )
                metrics.record_abort(trace_id, _now_ms(), reason)
                await _send_abort(stream, trace_id, node.peer_id(), secret, reason)
                sent_terminal_message = True
                return

            if decision.phase == NegotiationPhase.COUNTER.value and include_counter:
                _log(
                    verbose,
                    agent_name,
                    f"decision COUNTER trace={trace_id} terms={decision.payload.get('counter_terms', {})}",
                    agent_log_path,
                )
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
                _log(verbose, agent_name, f"send COUNTER trace={trace_id}", agent_log_path)
                transition_log.append(
                    {"from": "PROPOSE", "to": "COUNTER", "action": "send_counter", "guard": "policy_mismatch"}
                )

                second_propose = await _read_envelope(stream)
                _log(
                    verbose,
                    agent_name,
                    f"recv PROPOSE(round2) trace={trace_id} terms={second_propose.payload.get('terms', {})}",
                    agent_log_path,
                )
                error = _validate_incoming(second_propose, secret, replay, fsm, metrics)
                if error:
                    metrics.record_abort(trace_id, _now_ms(), error)
                    await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                    sent_terminal_message = True
                    return

                second_terms = dict(second_propose.payload.get("terms", {}))
                invariant = checker.validate_terms(
                    second_terms,
                    server_policy,
                    phase=NegotiationPhase.PROPOSE.value,
                )
                if not invariant.ok:
                    metrics.record_abort(trace_id, _now_ms(), invariant.code)
                    await _send_abort(stream, trace_id, node.peer_id(), secret, invariant.code)
                    sent_terminal_message = True
                    return
                accepted_terms = second_terms
                transition_log.append(
                    {
                        "from": "COUNTER",
                        "to": "PROPOSE",
                        "action": "recv_second_propose",
                        "guard": "invariant_ok",
                    }
                )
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
                    _log(
                        verbose,
                        agent_name,
                        f"decision ABORT(trace={trace_id}) after round2 policy mismatch",
                        agent_log_path,
                    )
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
            _log(verbose, agent_name, f"recv COMMIT trace={trace_id}", agent_log_path)
            error = _validate_incoming(commit, secret, replay, fsm, metrics)
            if error:
                metrics.record_abort(trace_id, _now_ms(), error)
                await _send_abort(stream, trace_id, node.peer_id(), secret, error)
                sent_terminal_message = True
                return
            commit_invariant = checker.validate_terms(
                accepted_terms or incoming_terms,
                server_policy,
                phase=NegotiationPhase.COMMIT.value,
            )
            if not commit_invariant.ok:
                metrics.record_abort(trace_id, _now_ms(), commit_invariant.code)
                await _send_abort(
                    stream, trace_id, node.peer_id(), secret, commit_invariant.code
                )
                sent_terminal_message = True
                return
            transition_log.append(
                {"from": "PROPOSE", "to": "COMMIT", "action": "recv_commit", "guard": "invariant_ok"}
            )

            commit_ack = NegotiationEnvelope(
                protocol_id=NEGOTIATION_PROTOCOL_ID,
                phase=NegotiationPhase.COMMIT.value,
                sender_peer_id=node.peer_id(),
                payload={"ack": True},
                trace_id=trace_id,
                timestamp_ms=_now_ms(),
            )
            await _write_envelope(stream, commit_ack, secret)
            _log(verbose, agent_name, f"send COMMIT_ACK trace={trace_id}", agent_log_path)
            sent_terminal_message = True
            metrics.record_commit(trace_id, _now_ms())
            execution_result = _execute_after_commit(
                adapter=execution_adapter,
                backend=execute_backend,
                action=execute_action,
                agreement_hash=str(commit.payload.get("agreement_hash", "unknown")),
                execute_address=execute_address,
                trace_id=trace_id,
                retries=execute_retries,
                timeout_s=execute_timeout_s,
                rollback_behavior=execute_rollback,
            )
            if execution_result is not None:
                _log(
                    verbose,
                    agent_name,
                    "execution "
                    + ("ok" if execution_result.ok else "fail")
                    + f" backend={execution_result.backend} tx={execution_result.tx_id}",
                    agent_log_path,
                )
                phase = "EXECUTE_OK" if execution_result.ok else "EXECUTE_FAIL"
                metrics.record_phase(
                    trace_id,
                    phase,
                    _now_ms(),
                    {
                        "backend": execution_result.backend,
                        "tx_id": execution_result.tx_id,
                        "error": execution_result.error,
                    },
                )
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
            if trace_id:
                export_formal_model_artifact(
                    trace_id=trace_id,
                    transitions=transition_log,
                    output_dir=formal_model_dir,
                )
            if verbose:
                print(json.dumps(metrics.summary(), indent=2))
            if agent_log_path:
                with open(agent_log_path, "a", encoding="utf-8") as fp:
                    fp.write(f"{json.dumps(metrics.summary())}\n")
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
            print(f"[{agent_name}] listening on: {server_addr}")
        if agent_log_path:
            with open(agent_log_path, "a", encoding="utf-8") as fp:
                fp.write(f"[{agent_name}] listening on: {server_addr}\n")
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
    execute_backend: str = "none",
    execute_action: str = "",
    execute_rpc_url: str = "",
    execute_token: str = "",
    execute_private_key: str = "",
    execute_chain_id: int = 0,
    execute_address: str = "",
    negotiator_backend: str = "rule",
    llm_provider: str = "mock",
    llm_base_url: str = "http://localhost:1234/v1",
    llm_model: str = "local-model",
    llm_api_key: str = "",
    llm_timeout_s: float = 30.0,
    agent_name: str = "client",
    agent_log_path: str | None = None,
    agentic_loop_enabled: bool = False,
    memory_store_path: str = "artifacts/memory/agent_memory.jsonl",
    reproducibility_mode: str = "deterministic",
    formal_model_dir: str = "artifacts/formal_models",
    execute_retries: int = 0,
    execute_timeout_s: float = 15.0,
    execute_rollback: str = "none",
) -> None:
    if not PY_LIBP2P_AVAILABLE or multiaddr is None or info_from_p2p_addr is None:
        raise RuntimeError("py-libp2p is required for live client mode.")
    if not destination:
        raise ValueError("--destination is required for client mode")

    node = ArenaNode()
    metrics = MetricsCollector()
    fsm = NegotiationFSM(timeout_ms=15_000)
    checker = ProtocolInvariantChecker()
    memory_store = JsonlMemoryStore(memory_store_path)
    if negotiator_backend == "llm":
        llm_client = _make_llm_client(
            llm_provider,
            base_url=llm_base_url,
            model=llm_model,
            api_key=llm_api_key,
            timeout_s=llm_timeout_s,
        )
        ai_runtime = AINegotiationRuntime(
            negotiator=LLMNegotiator(
                llm_client=llm_client,
                deterministic_fallback=(reproducibility_mode == "deterministic"),
                strict_output_contract=(reproducibility_mode == "deterministic"),
            ),
            agentic_loop_enabled=agentic_loop_enabled,
            memory_store=memory_store,
        )
    else:
        ai_runtime = AINegotiationRuntime(
            agentic_loop_enabled=agentic_loop_enabled,
            memory_store=memory_store,
        )
    local_policy = ai_runtime.build_policy(intent)
    initial_terms = ai_runtime.build_initial_proposal(
        local_policy,
        intent=intent,
        trace_id=trace_id or "pending-trace",
        agent_id=agent_name,
    )
    invariant = checker.validate_terms(
        dict(initial_terms),
        local_policy,
        phase=NegotiationPhase.PROPOSE.value,
    )
    if not invariant.ok:
        raise RuntimeError(f"Initial proposal blocked by invariant checker: {invariant.code}")
    execution_adapter = _make_execution_adapter(
        backend=execute_backend,
        rpc_url=execute_rpc_url,
        token=execute_token,
        private_key=execute_private_key,
        chain_id=execute_chain_id,
    )

    await node.start([])
    try:
        transition_log: list[dict[str, Any]] = []
        info = info_from_p2p_addr(multiaddr.Multiaddr(destination))
        await node.connect(destination)
        _log(verbose, agent_name, f"connected to {info.peer_id}", agent_log_path)
        stream = await node.open_stream(info.peer_id, [NEGOTIATION_PROTOCOL_ID])
        if trace_id is None:
            trace_id = f"live-{_now_ms()}-{node.peer_id()[:8]}"
        metrics.record_start(trace_id, _now_ms())
        transition_log.append(
            {"from": "START", "to": "HELLO", "action": "send_hello", "guard": "local_ready"}
        )

        hello = NegotiationEnvelope(
            protocol_id=NEGOTIATION_PROTOCOL_ID,
            phase=NegotiationPhase.HELLO.value,
            sender_peer_id=node.peer_id(),
            payload={"capabilities": ["negotiate-v1"]},
            trace_id=trace_id,
            timestamp_ms=_now_ms(),
        )
        await _write_envelope(stream, hello, secret)
        _log(verbose, agent_name, f"send HELLO trace={trace_id}", agent_log_path)
        fsm.apply(trace_id, NegotiationPhase.HELLO, now_ms=hello.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.HELLO.value, hello.timestamp_ms)

        hello_ack = await _read_envelope(stream)
        _log(verbose, agent_name, f"recv HELLO_ACK trace={trace_id}", agent_log_path)
        transition_log.append(
            {"from": "HELLO", "to": "HELLO", "action": "recv_hello_ack", "guard": "signature_ok"}
        )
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
        _log(
            verbose,
            agent_name,
            f"send PROPOSE trace={trace_id} terms={propose.payload.get('terms', {})}",
            agent_log_path,
        )
        fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=propose.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.PROPOSE.value, propose.timestamp_ms)
        transition_log.append(
            {"from": "HELLO", "to": "PROPOSE", "action": "send_propose", "guard": "invariant_ok"}
        )

        if include_counter:
            counter = await _read_envelope(stream)
            _log(
                verbose,
                agent_name,
                f"recv COUNTER trace={trace_id} counter_terms={counter.payload.get('counter_terms', {})}",
                agent_log_path,
            )
            _raise_if_abort(counter)
            if counter.phase != NegotiationPhase.COUNTER.value:
                raise RuntimeError(f"Expected COUNTER, got {counter.phase}")
            if not verify_envelope_signature(counter, secret):
                raise RuntimeError("Server COUNTER signature is invalid.")
            fsm.apply(trace_id, NegotiationPhase.COUNTER, now_ms=counter.timestamp_ms)
            metrics.record_phase(trace_id, NegotiationPhase.COUNTER.value, counter.timestamp_ms)
            transition_log.append(
                {"from": "PROPOSE", "to": "COUNTER", "action": "recv_counter", "guard": "signature_ok"}
            )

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
            _log(
                verbose,
                agent_name,
                f"send PROPOSE(round2) trace={trace_id} terms={second_propose.payload.get('terms', {})}",
                agent_log_path,
            )
            fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=second_propose.timestamp_ms)
            metrics.record_phase(
                trace_id, NegotiationPhase.PROPOSE.value, second_propose.timestamp_ms
            )
            transition_log.append(
                {"from": "COUNTER", "to": "PROPOSE", "action": "send_second_propose", "guard": "counter_received"}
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
        _log(verbose, agent_name, f"send COMMIT trace={trace_id}", agent_log_path)
        fsm.apply(trace_id, NegotiationPhase.COMMIT, now_ms=commit.timestamp_ms)
        metrics.record_phase(trace_id, NegotiationPhase.COMMIT.value, commit.timestamp_ms)
        transition_log.append(
            {"from": "PROPOSE", "to": "COMMIT", "action": "send_commit", "guard": "ready_to_commit"}
        )

        commit_ack = await _read_envelope(stream)
        _log(verbose, agent_name, f"recv COMMIT_ACK trace={trace_id}", agent_log_path)
        _raise_if_abort(commit_ack)
        if commit_ack.phase != NegotiationPhase.COMMIT.value:
            raise RuntimeError(f"Expected COMMIT ACK, got {commit_ack.phase}")
        if not verify_envelope_signature(commit_ack, secret):
            raise RuntimeError("Server COMMIT ACK signature is invalid.")

        metrics.record_commit(trace_id, _now_ms())
        execution_result = _execute_after_commit(
            adapter=execution_adapter,
            backend=execute_backend,
            action=execute_action,
            agreement_hash=str(commit.payload.get("agreement_hash", "unknown")),
            execute_address=execute_address,
            trace_id=trace_id,
            retries=execute_retries,
            timeout_s=execute_timeout_s,
            rollback_behavior=execute_rollback,
        )
        if execution_result is not None:
            _log(
                verbose,
                agent_name,
                "execution "
                + ("ok" if execution_result.ok else "fail")
                + f" backend={execution_result.backend} tx={execution_result.tx_id}",
                agent_log_path,
            )
            phase = "EXECUTE_OK" if execution_result.ok else "EXECUTE_FAIL"
            metrics.record_phase(
                trace_id,
                phase,
                _now_ms(),
                {
                    "backend": execution_result.backend,
                    "tx_id": execution_result.tx_id,
                    "error": execution_result.error,
                },
            )
        if output_trace:
            metrics.export_trace(trace_id, output_trace)
        export_formal_model_artifact(
            trace_id=trace_id,
            transitions=transition_log,
            output_dir=formal_model_dir,
        )
        if verbose:
            print(json.dumps(metrics.summary(), indent=2))
        if agent_log_path:
            with open(agent_log_path, "a", encoding="utf-8") as fp:
                fp.write(f"{json.dumps(metrics.summary())}\n")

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
            1,
            True,
            args.execute_backend,
            args.execute_action,
            args.execute_rpc_url,
            args.execute_token,
            args.execute_private_key,
            args.execute_chain_id,
            args.execute_address,
            args.negotiator,
            args.llm_provider,
            args.llm_base_url,
            args.llm_model,
            args.llm_api_key,
            args.llm_timeout_s,
            "server",
            None,
            args.agentic_loop,
            args.memory_store_path,
            args.reproducibility_mode,
            args.formal_model_dir,
            args.execute_retries,
            args.execute_timeout_s,
            args.execute_rollback,
        )
        return
    trio.run(
        run_client,
        args.destination,
        args.counter,
        args.secret,
        args.output_trace,
        args.intent,
        None,
        True,
        0.0,
        args.execute_backend,
        args.execute_action,
        args.execute_rpc_url,
        args.execute_token,
        args.execute_private_key,
        args.execute_chain_id,
        args.execute_address,
        args.negotiator,
        args.llm_provider,
        args.llm_base_url,
        args.llm_model,
        args.llm_api_key,
        args.llm_timeout_s,
        "client",
        None,
        args.agentic_loop,
        args.memory_store_path,
        args.reproducibility_mode,
        args.formal_model_dir,
        args.execute_retries,
        args.execute_timeout_s,
        args.execute_rollback,
    )


if __name__ == "__main__":
    main()
