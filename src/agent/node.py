"""Node wrapper around py-libp2p host lifecycle."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Any

NEGOTIATION_PROTOCOL_ID = "/arena/negotiation/1.0.0"

try:
    import multiaddr  # type: ignore
    from libp2p import new_host  # type: ignore
    from libp2p.tools.utils import info_from_p2p_addr  # type: ignore

    PY_LIBP2P_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised in environments without libp2p
    PY_LIBP2P_AVAILABLE = False
    multiaddr = None
    new_host = None
    info_from_p2p_addr = None


class ArenaNode:
    """A small adapter that isolates direct py-libp2p usage."""

    def __init__(
        self,
        host: Any | None = None,
        host_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._host = host
        self._host_factory = host_factory
        self._run_context: Any | None = None
        self._started = False

    @property
    def host(self) -> Any:
        """Expose underlying host for advanced operations."""
        if self._host is None:
            raise RuntimeError("Host not initialized. Call start() first.")
        return self._host

    def register_negotiation_stream_handler(
        self,
        handler: Callable[[Any], Awaitable[None]],
        protocol_id: str = NEGOTIATION_PROTOCOL_ID,
    ) -> None:
        """Attach the negotiation protocol handler to the host."""
        if self._host is None:
            self._host = self._build_host()
        self.host.set_stream_handler(protocol_id, handler)

    async def start(self, listen_addrs: Sequence[str]) -> None:
        """Create (if needed) and run a host with the given addresses."""
        if self._started:
            return

        if self._host is None:
            self._host = self._build_host()

        listen_values: list[Any] = []
        if PY_LIBP2P_AVAILABLE and multiaddr is not None:
            listen_values = [multiaddr.Multiaddr(addr) for addr in listen_addrs]
        else:
            listen_values = list(listen_addrs)

        self._run_context = self.host.run(listen_addrs=listen_values)
        await self._run_context.__aenter__()
        self._started = True

    async def stop(self) -> None:
        """Stop the host context if running."""
        if not self._started or self._run_context is None:
            return
        await self._run_context.__aexit__(None, None, None)
        self._run_context = None
        self._started = False

    def peer_id(self) -> str:
        """Return host peer ID as string."""
        peer = self.host.get_id()
        if hasattr(peer, "to_string"):
            return peer.to_string()
        return str(peer)

    def get_addrs(self) -> list[str]:
        """Return host listening addresses."""
        return [str(addr) for addr in self.host.get_addrs()]

    async def connect(self, peer_multiaddr: str) -> None:
        """Connect to another peer from full multiaddr."""
        if not PY_LIBP2P_AVAILABLE or info_from_p2p_addr is None or multiaddr is None:
            raise RuntimeError("py-libp2p is required for connect().")

        peer_info = info_from_p2p_addr(multiaddr.Multiaddr(peer_multiaddr))
        await self.host.connect(peer_info)

    async def open_stream(self, peer_id: Any, protocol_ids: Sequence[str]) -> Any:
        """Open a new stream to peer with protocol list."""
        return await self.host.new_stream(peer_id, list(protocol_ids))

    def _build_host(self) -> Any:
        if self._host_factory is not None:
            return self._host_factory()
        if not PY_LIBP2P_AVAILABLE or new_host is None:
            raise RuntimeError(
                "py-libp2p is not installed. Install dependency:\n"
                "libp2p @ git+https://github.com/libp2p/py-libp2p.git@"
                "74a61c2167eacc0cbfdaed2ecc398c88afb7d33c"
            )
        return new_host()
