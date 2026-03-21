"""BLE gateway / proxy handoff layer (outside py-libp2p transport stack).

Use this package to exchange small bootstrap payloads over BLE (via optional
``bleak``; see also :mod:`ble`), then pass a normal multiaddr into ``py-libp2p``
(TCP/QUIC/WebSocket).

See ``docs/ble_gateway_examples.md`` and upstream discussion:
https://github.com/libp2p/py-libp2p/discussions/1291
"""

from .handoff import HandoffPayload, load_handoff, save_handoff

__all__ = ["HandoffPayload", "load_handoff", "save_handoff"]
