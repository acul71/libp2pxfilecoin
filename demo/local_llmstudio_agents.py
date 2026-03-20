"""Run a two-agent live demo with rich logs using LLM negotiator."""

from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from cli.run_agent import run_client, run_server
import trio


async def run_demo(
    port: int,
    include_counter: bool,
    llm_provider: str,
    llm_base_url: str,
    llm_model: str,
    llm_api_key: str,
    llm_timeout_s: float,
    execute_backend: str,
    save_logs: str,
) -> None:
    secret = "llmstudio-demo-secret"
    if save_logs:
        base = Path(save_logs)
        base.mkdir(parents=True, exist_ok=True)
    else:
        base = Path(tempfile.mkdtemp(prefix="llmstudio_demo_"))
    addr_file = base / "server_addr.txt"
    server_trace = base / "server_trace.json"
    client_trace = base / "client_trace.json"
    server_log = base / "agent_a.log"
    client_log = base / "agent_b.log"
    for path in [addr_file, server_trace, client_trace, server_log, client_log]:
        if path.exists():
            path.unlink()

    async with trio.open_nursery() as nursery:
        nursery.start_soon(
            run_server,
            port,
            include_counter,
            secret,
            str(server_trace),
            str(addr_file),
            "Need private exchange under 450ms with 97% reliability",
            1,
            True,
            execute_backend,
            "",
            "",
            "",
            "",
            0,
            "",
            "llm",
            llm_provider,
            llm_base_url,
            llm_model,
            llm_api_key,
            llm_timeout_s,
            "Agent-A",
            str(server_log),
        )

        with trio.fail_after(20):
            while not addr_file.exists():
                await trio.sleep(0.02)
        destination = addr_file.read_text(encoding="utf-8").strip()
        # Give libp2p host a brief window after address publication.
        await trio.sleep(0.1)

        await run_client(
            destination=destination,
            include_counter=include_counter,
            secret=secret,
            output_trace=str(client_trace),
            intent="Need private exchange under 500ms and 95% reliability",
            trace_id="llmstudio-demo-trace",
            verbose=True,
            phase_delay_s=0.0,
            execute_backend=execute_backend,
            execute_action="",
            execute_rpc_url="",
            execute_token="",
            execute_private_key="",
            execute_chain_id=0,
            execute_address="",
            negotiator_backend="llm",
            llm_provider=llm_provider,
            llm_base_url=llm_base_url,
            llm_model=llm_model,
            llm_api_key=llm_api_key,
            llm_timeout_s=llm_timeout_s,
            agent_name="Agent-B",
            agent_log_path=str(client_log),
        )

    print("\nDemo artifacts:")
    print(f"- output dir: {base}")
    print(f"- server trace: {server_trace}")
    print(f"- client trace: {client_trace}")
    print(f"- server log: {server_log}")
    print(f"- client log: {client_log}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Two-agent LM Studio live negotiation demo")
    parser.add_argument("--port", type=int, default=9071)
    parser.add_argument("--counter", action="store_true")
    parser.add_argument(
        "--llm-provider",
        choices=["mock", "lmstudio", "openai-compatible"],
        default="lmstudio",
    )
    parser.add_argument("--llm-base-url", type=str, default="http://localhost:1234/v1")
    parser.add_argument("--llm-model", type=str, default="local-model")
    parser.add_argument("--llm-api-key", type=str, default="")
    parser.add_argument("--llm-timeout-s", type=float, default=30.0)
    parser.add_argument(
        "--execute-backend",
        choices=["none", "mock", "fevm", "lotus"],
        default="none",
    )
    parser.add_argument(
        "--save-logs",
        type=str,
        default="",
        help="Optional directory to persist agent logs and traces.",
    )
    args = parser.parse_args()

    trio.run(
        run_demo,
        args.port,
        args.counter,
        args.llm_provider,
        args.llm_base_url,
        args.llm_model,
        args.llm_api_key,
        args.llm_timeout_s,
        args.execute_backend,
        args.save_logs,
    )


if __name__ == "__main__":
    main()
