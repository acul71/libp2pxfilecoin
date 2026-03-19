from __future__ import annotations

from pathlib import Path
import tempfile

from cli.run_agent import run_client, run_server
import trio


def test_live_server_client_commit_flow() -> None:
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            addr_file = base / "addr.txt"
            server_trace = base / "server_trace.json"
            client_trace = base / "client_trace.json"
            secret = "shared-secret"
            port = 9121

            async with trio.open_nursery() as nursery:
                nursery.start_soon(
                    run_server,
                    port,
                    True,
                    secret,
                    str(server_trace),
                    str(addr_file),
                )

                for _ in range(200):
                    if addr_file.exists():
                        break
                    await trio.sleep(0.01)
                assert addr_file.exists(), "Server should write destination address."

                destination = addr_file.read_text(encoding="utf-8").strip()
                await run_client(destination, True, secret, str(client_trace))

            assert server_trace.exists()
            assert client_trace.exists()
            assert '"status": "committed"' in server_trace.read_text(encoding="utf-8")
            assert '"status": "committed"' in client_trace.read_text(encoding="utf-8")

    trio.run(_run)


def test_live_client_invalid_secret_aborts() -> None:
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            addr_file = base / "addr.txt"
            server_trace = base / "server_trace.json"
            secret = "shared-secret"
            bad_secret = "wrong-secret"
            port = 9122

            async with trio.open_nursery() as nursery:
                nursery.start_soon(
                    run_server,
                    port,
                    False,
                    secret,
                    str(server_trace),
                    str(addr_file),
                )

                for _ in range(200):
                    if addr_file.exists():
                        break
                    await trio.sleep(0.01)
                assert addr_file.exists(), "Server should write destination address."

                destination = addr_file.read_text(encoding="utf-8").strip()
                try:
                    await run_client(destination, False, bad_secret, None)
                    assert False, "Client should fail with wrong secret."
                except RuntimeError as exc:
                    assert "aborted" in str(exc).lower()

            assert server_trace.exists()
            content = server_trace.read_text(encoding="utf-8")
            assert "INVALID_SIG" in content

    trio.run(_run)
