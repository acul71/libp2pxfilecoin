"""Run stress and chaos tests for negotiation MVP topologies."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import tempfile
import time

from cli.run_agent import run_client, run_server
import trio


@dataclass(slots=True)
class ChaosResult:
    pair_id: int
    mode: str
    ok: bool
    error: str = ""


async def _wait_for_file(path: Path, timeout_s: float = 20.0) -> None:
    with trio.fail_after(timeout_s):
        while not path.exists():
            await trio.sleep(0.02)


async def _run_chaos_pair(
    pair_id: int,
    port: int,
    mode: str,
    result_send: trio.MemorySendChannel[ChaosResult],
) -> None:
    secret = f"chaos-secret-{pair_id}"
    client_secret = secret
    phase_delay_s = 0.0
    if mode == "wrong-secret":
        client_secret = f"wrong-{secret}"
    elif mode == "timeout":
        # Server timeout window is 15s; delay above this forces ABORT/TIMEOUT path.
        phase_delay_s = 16.0

    with tempfile.TemporaryDirectory(prefix=f"chaos_{pair_id}_") as tmp_dir:
        base = Path(tmp_dir)
        addr_file = base / "addr.txt"

        async with trio.open_nursery() as nursery:
            nursery.start_soon(
                run_server,
                port,
                True,
                secret,
                None,
                str(addr_file),
                "Need private exchange under 450ms and 97% reliability",
                1,
                False,
            )
            await _wait_for_file(addr_file)
            destination = addr_file.read_text(encoding="utf-8").strip()

            try:
                await run_client(
                    destination=destination,
                    include_counter=True,
                    secret=client_secret,
                    output_trace=None,
                    intent="Need private exchange under 500ms and 95% reliability",
                    trace_id=f"chaos-{mode}-{pair_id}",
                    verbose=False,
                    phase_delay_s=phase_delay_s,
                )
                await result_send.send(ChaosResult(pair_id=pair_id, mode=mode, ok=True))
            except Exception as exc:  # pragma: no cover - runtime behavior path
                await result_send.send(
                    ChaosResult(pair_id=pair_id, mode=mode, ok=False, error=str(exc))
                )
            finally:
                nursery.cancel_scope.cancel()


async def run_chaos_suite(
    mode: str, pairs: int, start_port: int, max_concurrency: int
) -> list[ChaosResult]:
    send_ch, recv_ch = trio.open_memory_channel[ChaosResult](pairs)
    semaphore = trio.Semaphore(max_concurrency)

    async def guarded(pair_id: int) -> None:
        async with semaphore:
            await _run_chaos_pair(pair_id, start_port + pair_id, mode, send_ch)

    async with trio.open_nursery() as nursery:
        for pair_id in range(pairs):
            nursery.start_soon(guarded, pair_id)
        results = [await recv_ch.receive() for _ in range(pairs)]
    return sorted(results, key=lambda item: item.pair_id)


def _summarize(results: list[ChaosResult]) -> tuple[int, int]:
    ok = len([result for result in results if result.ok])
    failed = len(results) - ok
    return ok, failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Run extreme timeout/chaos tests")
    parser.add_argument(
        "--mode",
        choices=["wrong-secret", "timeout"],
        required=True,
        help="Chaos mode to execute",
    )
    parser.add_argument("--pairs", type=int, default=8, help="Number of pairs to run.")
    parser.add_argument("--start-port", type=int, default=9800, help="Base server port.")
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=8,
        help="Max concurrent pair runs.",
    )
    args = parser.parse_args()

    started = time.time()
    results = trio.run(
        run_chaos_suite, args.mode, args.pairs, args.start_port, args.max_concurrency
    )
    elapsed = time.time() - started

    ok, failed = _summarize(results)
    print(
        f"Chaos mode={args.mode} pairs={args.pairs} finished. "
        f"ok={ok} failed={failed} elapsed={elapsed:.2f}s"
    )
    if failed:
        print("Failure samples:")
        for item in [result for result in results if not result.ok][:10]:
            print(f" - pair {item.pair_id}: {item.error}")


if __name__ == "__main__":
    main()
