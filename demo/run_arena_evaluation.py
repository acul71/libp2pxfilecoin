"""Run reproducible ARENA-style evaluation profiles and emit report packs."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from cli.run_agent import run_demo
from evaluation.evaluator import ARENAEvaluator, PROFILE_PRESETS


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ARENA evaluator report pack")
    parser.add_argument(
        "--profile",
        choices=["small", "medium", "stress", "adversarial"],
        default="small",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="demo/reports",
        help="Base output directory for generated report packs.",
    )
    args = parser.parse_args()

    profile = PROFILE_PRESETS[args.profile]
    sessions = []
    # Keep runtime practical; each profile maps to batch size, not actual peer count.
    batch_runs = {"small": 3, "medium": 6, "stress": 10, "adversarial": 6}[profile.name]
    for _ in range(batch_runs):
        summary = run_demo(include_counter=profile.include_counter)
        sessions.append(
            {
                "ok": bool(summary["committed_runs"]),
                "latency_ms": int(summary["avg_latency_ms"]),
                "adversarial_mode": profile.adversarial_mode,
            }
        )

    evaluator = ARENAEvaluator()
    summary = evaluator.summarize(profile=profile, session_results=sessions, execution_results=[])
    stamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
    target = Path(args.output_dir) / f"{profile.name}_{stamp}"
    json_path, md_path = evaluator.write_report_pack(
        output_dir=str(target),
        summary=summary,
        details={"sessions": sessions},
    )
    print(f"Generated report: {json_path}")
    print(f"Generated report: {md_path}")


if __name__ == "__main__":
    main()
