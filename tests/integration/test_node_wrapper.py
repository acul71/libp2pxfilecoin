from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import trio

from agent.node import ArenaNode


class _FakeRunContext:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    async def __aenter__(self) -> "_FakeRunContext":
        self.started = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        self.stopped = True


class _FakePeerID:
    def to_string(self) -> str:
        return "fake-peer-id"


class _FakeHost:
    def __init__(self) -> None:
        self.handlers: dict[str, Callable[[Any], Awaitable[None]]] = {}
        self.run_context = _FakeRunContext()

    def run(self, listen_addrs: list[str]) -> _FakeRunContext:
        self.listen_addrs = listen_addrs
        return self.run_context

    def set_stream_handler(self, protocol_id: str, handler: Callable[[Any], Awaitable[None]]) -> None:
        self.handlers[protocol_id] = handler

    def get_id(self) -> _FakePeerID:
        return _FakePeerID()

    def get_addrs(self) -> list[str]:
        return ["/ip4/127.0.0.1/tcp/1234"]

    async def new_stream(self, peer_id: str, protocols: list[str]) -> dict[str, Any]:
        return {"peer_id": peer_id, "protocols": protocols}


def test_node_wrapper_lifecycle_and_handler_registration() -> None:
    async def _run() -> None:
        host = _FakeHost()
        node = ArenaNode(host=host)

        async def handler(_stream: Any) -> None:
            return None

        node.register_negotiation_stream_handler(handler)
        assert "/arena/negotiation/1.0.0" in host.handlers

        await node.start(["/ip4/127.0.0.1/tcp/0"])
        assert host.run_context.started
        assert node.peer_id() == "fake-peer-id"

        stream = await node.open_stream("peer-b", ["/arena/negotiation/1.0.0"])
        assert stream["peer_id"] == "peer-b"

        await node.stop()
        assert host.run_context.stopped

    trio.run(_run)
