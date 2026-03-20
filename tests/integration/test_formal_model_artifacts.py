from __future__ import annotations

from ai_agent.invariants import export_formal_model_artifact


def test_export_formal_model_artifact(tmp_path) -> None:
    out = export_formal_model_artifact(
        trace_id="trace-model-1",
        transitions=[{"from": "HELLO", "to": "PROPOSE", "action": "send_propose", "guard": "ok"}],
        output_dir=str(tmp_path),
    )
    assert out.exists()
    assert out.name == "trace-model-1.json"
