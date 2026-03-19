from __future__ import annotations

from pathlib import Path
import tempfile

from cli.run_agent import run_demo
from metrics.collector import MetricsCollector
from protocol.envelope import NegotiationEnvelope
from protocol.negotiation_fsm import NegotiationFSM, NegotiationPhase
from security.replay_guard import ReplayGuard
from security.signature import sign_envelope, verify_envelope_signature


def test_negotiation_flow_reaches_commit() -> None:
    summary = run_demo(include_counter=True)
    assert summary["total_runs"] == 1
    assert summary["committed_runs"] == 1
    assert summary["success_rate"] == 1.0


def test_envelope_signature_and_replay_guard() -> None:
    envelope = NegotiationEnvelope(
        protocol_id="/arena/negotiation/1.0.0",
        phase=NegotiationPhase.HELLO.value,
        sender_peer_id="agent-a",
        payload={"hello": True},
        timestamp_ms=1_000,
    )
    sign_envelope(envelope, "secret")
    assert verify_envelope_signature(envelope, "secret")

    replay = ReplayGuard()
    assert replay.validate(envelope, now_ms=1_500) is None
    assert replay.validate(envelope, now_ms=1_600) == "REPLAY_DETECTED"


def test_metrics_trace_export() -> None:
    metrics = MetricsCollector()
    trace_id = "trace-1"
    metrics.record_start(trace_id, 1000)
    metrics.record_phase(trace_id, "HELLO", 1100)
    metrics.record_commit(trace_id, 1200)

    with tempfile.TemporaryDirectory() as tmp_dir:
        output_path = Path(tmp_dir) / "trace.json"
        metrics.export_trace(trace_id, output_path)
        assert output_path.exists()
        content = output_path.read_text(encoding="utf-8")
        assert trace_id in content


def test_node_fsm_happy_path() -> None:
    fsm = NegotiationFSM(timeout_ms=1000)
    trace_id = "trace-2"
    fsm.apply(trace_id, NegotiationPhase.HELLO, now_ms=0)
    fsm.apply(trace_id, NegotiationPhase.PROPOSE, now_ms=10)
    fsm.apply(trace_id, NegotiationPhase.COMMIT, now_ms=20)
    session = fsm.get_session(trace_id)
    assert session is not None
    assert session.phase is NegotiationPhase.COMMIT
