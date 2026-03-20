from __future__ import annotations

from pathlib import Path

from evaluation.evaluator import ARENAEvaluator, PROFILE_PRESETS


def test_arena_evaluator_writes_report_pack(tmp_path: Path) -> None:
    evaluator = ARENAEvaluator()
    summary = evaluator.summarize(
        profile=PROFILE_PRESETS["small"],
        session_results=[{"ok": True, "latency_ms": 4}, {"ok": False, "latency_ms": 0}],
        execution_results=[{"ok": True}, {"ok": False}],
    )
    json_path, md_path = evaluator.write_report_pack(
        output_dir=str(tmp_path / "reports"),
        summary=summary,
        details={"sessions": 2},
    )
    assert json_path.exists()
    assert md_path.exists()
