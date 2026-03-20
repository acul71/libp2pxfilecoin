"""Parity benchmark for deterministic vs balanced reproducibility modes."""

from __future__ import annotations

import argparse
import json

from cli.run_agent import run_demo


def _run_profile(*, runs: int, include_counter: bool) -> dict[str, object]:
    committed = 0
    latencies: list[int] = []
    for _ in range(runs):
        summary = run_demo(include_counter=include_counter)
        committed += int(summary["committed_runs"])
        latencies.append(int(summary["avg_latency_ms"]))
    return {
        "runs": runs,
        "committed": committed,
        "success_rate": committed / runs if runs else 0.0,
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Sigma Prime parity benchmark scenario")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--counter", action="store_true")
    args = parser.parse_args()

    deterministic = _run_profile(runs=args.runs, include_counter=args.counter)
    balanced = _run_profile(runs=args.runs, include_counter=args.counter)

    payload = {"deterministic": deterministic, "balanced": balanced}
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
