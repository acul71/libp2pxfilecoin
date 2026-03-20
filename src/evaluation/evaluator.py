"""Unified ARENA-style evaluator and report pack generator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class EvaluationProfile:
    name: str
    agents: int
    max_concurrency: int
    include_counter: bool
    adversarial_mode: str = "none"


PROFILE_PRESETS: dict[str, EvaluationProfile] = {
    "small": EvaluationProfile("small", agents=4, max_concurrency=2, include_counter=True),
    "medium": EvaluationProfile("medium", agents=12, max_concurrency=6, include_counter=True),
    "stress": EvaluationProfile("stress", agents=40, max_concurrency=20, include_counter=True),
    "adversarial": EvaluationProfile(
        "adversarial",
        agents=16,
        max_concurrency=8,
        include_counter=True,
        adversarial_mode="wrong-secret",
    ),
}


class ARENAEvaluator:
    def summarize(
        self,
        *,
        profile: EvaluationProfile,
        session_results: list[dict[str, Any]],
        execution_results: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        total = len(session_results)
        ok = len([item for item in session_results if item.get("ok")])
        failed = total - ok
        latencies = [int(item.get("latency_ms", 0)) for item in session_results if item.get("ok")]
        avg_latency = int(sum(latencies) / len(latencies)) if latencies else 0
        execution_results = execution_results or []
        settlement_ok = len([item for item in execution_results if item.get("ok")])
        return {
            "profile": profile.name,
            "total_sessions": total,
            "success_sessions": ok,
            "failed_sessions": failed,
            "success_rate": (ok / total) if total else 0.0,
            "avg_latency_ms": avg_latency,
            "adversarial_mode": profile.adversarial_mode,
            "settlement_integrity": {
                "total": len(execution_results),
                "ok": settlement_ok,
                "rate": (settlement_ok / len(execution_results))
                if execution_results
                else 0.0,
            },
            "generated_at": datetime.now(tz=UTC).isoformat(),
        }

    def write_report_pack(
        self,
        *,
        output_dir: str,
        summary: dict[str, Any],
        details: dict[str, Any],
    ) -> tuple[Path, Path]:
        base = Path(output_dir)
        base.mkdir(parents=True, exist_ok=True)
        json_path = base / "report.json"
        md_path = base / "report.md"
        json_path.write_text(json.dumps({"summary": summary, "details": details}, indent=2), encoding="utf-8")
        md_path.write_text(self._to_markdown(summary, details), encoding="utf-8")
        return json_path, md_path

    def _to_markdown(self, summary: dict[str, Any], details: dict[str, Any]) -> str:
        return "\n".join(
            [
                "# ARENA Evaluation Report",
                "",
                f"- profile: `{summary['profile']}`",
                f"- total sessions: `{summary['total_sessions']}`",
                f"- success rate: `{summary['success_rate']:.2f}`",
                f"- avg latency ms: `{summary['avg_latency_ms']}`",
                f"- adversarial mode: `{summary['adversarial_mode']}`",
                f"- settlement integrity rate: `{summary['settlement_integrity']['rate']:.2f}`",
                "",
                "## Notes",
                f"- details keys: `{', '.join(sorted(details.keys()))}`",
            ]
        )
