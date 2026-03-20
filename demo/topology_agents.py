"""Run star (one-to-many) and mesh (many-to-many) MVP negotiation demos."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import tempfile
import time

from cli.run_agent import run_client, run_server
import trio


@dataclass(slots=True)
class SessionResult:
    source: int
    target: int
    ok: bool
    error: str = ""


async def _wait_for_paths(paths: list[Path], timeout_s: float = 20.0) -> None:
    with trio.fail_after(timeout_s):
        while True:
            if all(path.exists() for path in paths):
                return
            await trio.sleep(0.02)


async def _client_session(
    source: int,
    target: int,
    destination: str,
    include_counter: bool,
    send_ch: trio.MemorySendChannel[SessionResult],
) -> None:
    try:
        await run_client(
            destination=destination,
            include_counter=include_counter,
            secret=f"topology-secret-{target}",
            output_trace=None,
            intent=f"Agent {source} needs private exchange under 500ms and 95% reliability",
            trace_id=f"trace-{source}-to-{target}",
            verbose=False,
        )
        await send_ch.send(SessionResult(source=source, target=target, ok=True))
    except Exception as exc:  # pragma: no cover - runtime demo failure path
        await send_ch.send(
            SessionResult(source=source, target=target, ok=False, error=str(exc))
        )


async def run_star_topology(
    agents: int, start_port: int, include_counter: bool
) -> list[SessionResult]:
    if agents < 2:
        raise ValueError("--agents must be >= 2 for star topology.")

    coordinator_id = 0
    worker_ids = list(range(1, agents))
    expected_sessions = len(worker_ids)
    send_ch, recv_ch = trio.open_memory_channel[SessionResult](expected_sessions)

    with tempfile.TemporaryDirectory(prefix="mvp_star_") as tmp_dir:
        base = Path(tmp_dir)
        addr_files = [base / f"agent_{worker}_addr.txt" for worker in worker_ids]

        async with trio.open_nursery() as nursery:
            for worker in worker_ids:
                nursery.start_soon(
                    run_server,
                    start_port + worker,
                    include_counter,
                    f"topology-secret-{worker}",
                    None,
                    str(base / f"agent_{worker}_addr.txt"),
                    f"Worker {worker} requires private exchange under 450ms and 97% reliability",
                    1,
                    False,
                )

            await _wait_for_paths(addr_files)
            destinations = {
                worker: (base / f"agent_{worker}_addr.txt")
                .read_text(encoding="utf-8")
                .strip()
                for worker in worker_ids
            }

            for worker in worker_ids:
                nursery.start_soon(
                    _client_session,
                    coordinator_id,
                    worker,
                    destinations[worker],
                    include_counter,
                    send_ch,
                )

            results = [await recv_ch.receive() for _ in range(expected_sessions)]

        return results


async def run_mesh_topology(
    agents: int, start_port: int, include_counter: bool, max_concurrency: int
) -> list[SessionResult]:
    if agents < 2:
        raise ValueError("--agents must be >= 2 for mesh topology.")

    expected_sessions = agents * (agents - 1)
    send_ch, recv_ch = trio.open_memory_channel[SessionResult](expected_sessions)
    semaphore = trio.Semaphore(max_concurrency)

    with tempfile.TemporaryDirectory(prefix="mvp_mesh_") as tmp_dir:
        base = Path(tmp_dir)
        agent_ids = list(range(agents))
        addr_files = [base / f"agent_{agent_id}_addr.txt" for agent_id in agent_ids]

        async with trio.open_nursery() as nursery:
            for agent_id in agent_ids:
                nursery.start_soon(
                    run_server,
                    start_port + agent_id,
                    include_counter,
                    f"topology-secret-{agent_id}",
                    None,
                    str(base / f"agent_{agent_id}_addr.txt"),
                    f"Mesh node {agent_id} requires private exchange under 450ms and 97% reliability",
                    agents - 1,
                    False,
                )

            await _wait_for_paths(addr_files)
            destinations = {
                agent_id: (base / f"agent_{agent_id}_addr.txt")
                .read_text(encoding="utf-8")
                .strip()
                for agent_id in agent_ids
            }

            async def launch_session(source: int, target: int) -> None:
                async with semaphore:
                    await _client_session(
                        source=source,
                        target=target,
                        destination=destinations[target],
                        include_counter=include_counter,
                        send_ch=send_ch,
                    )

            for source in agent_ids:
                for target in agent_ids:
                    if source == target:
                        continue
                    nursery.start_soon(launch_session, source, target)

            results = [await recv_ch.receive() for _ in range(expected_sessions)]

        return results


def _print_summary(name: str, agents: int, results: list[SessionResult], elapsed_s: float) -> None:
    ok = [result for result in results if result.ok]
    failed = [result for result in results if not result.ok]
    print(
        f"{name} topology with {agents} agents finished. "
        f"Sessions: {len(results)}, success: {len(ok)}, failed: {len(failed)}, "
        f"elapsed: {elapsed_s:.2f}s"
    )
    if failed:
        print("Failure sample:")
        for item in failed[:10]:
            print(f" - {item.source}->{item.target}: {item.error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run star/mesh negotiation topologies")
    parser.add_argument(
        "--topology",
        choices=["star", "mesh"],
        default="star",
        help="Topology to run: one-to-many star or many-to-many mesh",
    )
    parser.add_argument("--agents", type=int, default=10, help="Total logical agents.")
    parser.add_argument("--start-port", type=int, default=9400, help="Base TCP port.")
    parser.add_argument("--counter", action="store_true", help="Enable COUNTER phase.")
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=32,
        help="Concurrency cap for mesh client sessions.",
    )
    args = parser.parse_args()

    started = time.time()
    if args.topology == "star":
        results = trio.run(run_star_topology, args.agents, args.start_port, args.counter)
    else:
        results = trio.run(
            run_mesh_topology,
            args.agents,
            args.start_port,
            args.counter,
            args.max_concurrency,
        )
    elapsed = time.time() - started
    _print_summary(args.topology, args.agents, results, elapsed)


if __name__ == "__main__":
    main()
