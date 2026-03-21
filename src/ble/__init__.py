"""
Application-layer BLE helpers (central / GATT client).

This is **not** a libp2p transport: use BLE only to exchange small bootstrap
payloads (e.g. multiaddr JSON), then dial with TCP/QUIC/WebSocket via
``py-libp2p``.

See ``docs/ble_gateway_examples.md`` and
https://github.com/libp2p/py-libp2p/discussions/1291
"""

from __future__ import annotations

from .errors import BleakNotInstalledError, BlePayloadError
from .gatt import read_gatt_char, write_gatt_char
from .handoff_io import parse_handoff_json_bytes, read_handoff_json, read_handoff_json_sync
from .scan import BleDeviceInfo, scan_devices

__all__ = [
    "BleakNotInstalledError",
    "BleDeviceInfo",
    "BlePayloadError",
    "parse_handoff_json_bytes",
    "read_gatt_char",
    "read_handoff_json",
    "read_handoff_json_sync",
    "scan_devices",
    "write_gatt_char",
]
