"""Optional BLE GATT read using bleak (Linux / Raspberry Pi)."""

from __future__ import annotations

import asyncio
import json
from typing import Any


async def read_handoff_json(
    device_address: str,
    char_uuid: str,
) -> dict[str, Any]:
    """
    Connect to ``device_address``, read GATT characteristic as UTF-8 JSON.

    Install optional dependency: ``pip install bleak`` (see
    ``examples/ble_gateway/requirements-optional.txt``).
    """
    try:
        from bleak import BleakClient
    except ImportError as exc:  # pragma: no cover - optional dep
        raise RuntimeError(
            "bleak is required for BLE reads. Install: "
            "pip install -r examples/ble_gateway/requirements-optional.txt"
        ) from exc

    async with BleakClient(device_address) as client:
        raw = await client.read_gatt_char(char_uuid)
    text = raw.decode("utf-8", errors="replace").strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("BLE payload must be a JSON object")
    return data


def read_handoff_json_sync(device_address: str, char_uuid: str) -> dict[str, Any]:
    return asyncio.run(read_handoff_json(device_address, char_uuid))
