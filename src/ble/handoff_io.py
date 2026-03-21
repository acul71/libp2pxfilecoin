"""Read libp2p handoff JSON from a GATT characteristic (UTF-8)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from .errors import BlePayloadError
from .gatt import read_gatt_char


def parse_handoff_json_bytes(raw: bytes) -> dict[str, Any]:
    """
    Parse UTF-8 JSON object from peripheral payload.

    Used by :func:`read_handoff_json` and for unit tests without hardware.
    """
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BlePayloadError(f"invalid JSON in BLE payload: {exc}") from exc
    if not isinstance(data, dict):
        raise BlePayloadError("BLE payload must be a JSON object")
    return data


async def read_handoff_json(device_address: str, char_uuid: str) -> dict[str, Any]:
    """
    Connect to ``device_address``, read GATT characteristic as UTF-8 JSON.

    Requires optional dependency ``bleak`` (``pip install -e '.[ble]'``).
    """
    raw = await read_gatt_char(device_address, char_uuid)
    return parse_handoff_json_bytes(raw)


def read_handoff_json_sync(device_address: str, char_uuid: str) -> dict[str, Any]:
    """Sync wrapper around :func:`read_handoff_json` (uses ``asyncio.run``)."""
    return asyncio.run(read_handoff_json(device_address, char_uuid))
