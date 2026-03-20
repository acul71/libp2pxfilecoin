"""Spawn many MVP agents and run concurrent negotiations over py-libp2p.

This demo treats one pair as two agents:
- 1 server agent
- 1 client agent

So `--agents 100` creates 50 server/client pairs.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import tempfile
import time

from cli.run_agent import run_client, run_server
import trio


@dataclass(slots=True)
class PairResult:
    pair_id: int
    ok: bool
    error: str = ""


async def _wait_for_file(path: Path, timeout_s: float = 15.0) -> None:
    with trio.fail_after(timeout_s):
        while not path.exists():
            await trio.sleep(0.02)


async def run_pair(
    pair_id: int,
    port: int,
    include_counter: bool,
    client_intent: str,
    server_intent: str,
    result_send: trio.MemorySendChannel[PairResult],
    work_dir: Path,
) -> None:
    secret = f"pair-secret-{pair_id}"
    addr_file = work_dir / f"pair_{pair_id}_addr.txt"
    server_trace = work_dir / f"pair_{pair_id}_server_trace.json"
    client_trace = work_dir / f"pair_{pair_id}_client_trace.json"

    try:
        async with trio.open_nursery() as nursery:
            nursery.start_soon(
                run_server,
                port,
                include_counter,
                secret,
                str(server_trace),
                str(addr_file),
                server_intent,
            )
            await _wait_for_file(addr_file)
            destination = addr_file.read_text(encoding="utf-8").strip()
            await run_client(
                destination,
                include_counter,
                secret,
                str(client_trace),
                client_intent,
            )
        await result_send.send(PairResult(pair_id=pair_id, ok=True))
    except Exception as exc:  # pragma: no cover - runtime demo failure path
        await result_send.send(PairResult(pair_id=pair_id, ok=False, error=str(exc)))


async def run_many_agents(
    agents: int,
    start_port: int,
    include_counter: bool,
    max_concurrency: int,
    client_intent: str,
    server_intent: str,
) -> list[PairResult]:
    if agents < 2 or agents % 2 != 0:
        raise ValueError("--agents must be an even integer >= 2.")

    pair_count = agents // 2
    send_ch, recv_ch = trio.open_memory_channel[PairResult](pair_count)
    semaphore = trio.Semaphore(max_concurrency)
    results: list[PairResult] = []

    with tempfile.TemporaryDirectory(prefix="mvp_agents_") as tmp_dir:
        work_dir = Path(tmp_dir)

        async def run_pair_guarded(pair_id: int, port: int) -> None:
            async with semaphore:
                await run_pair(
                    pair_id=pair_id,
                    port=port,
                    include_counter=include_counter,
                    client_intent=client_intent,
                    server_intent=server_intent,
                    result_send=send_ch,
                    work_dir=work_dir,
                )

        async with trio.open_nursery() as nursery:
            for pair_id in range(pair_count):
                nursery.start_soon(run_pair_guarded, pair_id, start_port + pair_id)

            for _ in range(pair_count):
                results.append(await recv_ch.receive())

    return sorted(results, key=lambda item: item.pair_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="Spawn many MVP agents over py-libp2p")
    parser.add_argument(
        "--agents",
        type=int,
        default=100,
        help="Total number of agents to spawn (must be even).",
    )
    parser.add_argument(
        "--start-port",
        type=int,
        default=9200,
        help="First server port; one port is used per server/client pair.",
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=25,
        help="Maximum concurrently running pairs.",
    )
    parser.add_argument(
        "--counter",
        action="store_true",
        help="Enable COUNTER -> PROPOSE loop in each pair.",
    )
    parser.add_argument(
        "--client-intent",
        type=str,
        default="Need private exchange under 500ms and 95% reliability",
        help="Client-side intent for all spawned agents.",
    )
    parser.add_argument(
        "--server-intent",
        type=str,
        default="Need private exchange under 450ms and 97% reliability",
        help="Server-side intent for all spawned agents.",
    )
    args = parser.parse_args()

    started = time.time()
    results = trio.run(
        run_many_agents,
        args.agents,
        args.start_port,
        args.counter,
        args.max_concurrency,
        args.client_intent,
        args.server_intent,
    )
    elapsed_s = time.time() - started

    success = [item for item in results if item.ok]
    failed = [item for item in results if not item.ok]

    print(
        f"Spawned {args.agents} agents ({len(results)} pairs). "
        f"Success pairs: {len(success)}, failed pairs: {len(failed)}. "
        f"Elapsed: {elapsed_s:.2f}s."
    )
    if failed:
        print("Failure details:")
        for item in failed[:10]:
            print(f" - pair {item.pair_id}: {item.error}")


if __name__ == "__main__":
    main()
