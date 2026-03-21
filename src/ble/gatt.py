"""GATT read/write via optional ``bleak`` (central role)."""

from __future__ import annotations

from .errors import BleakNotInstalledError


def _bleak_client():
    try:
        from bleak import BleakClient
    except ImportError as exc:  # pragma: no cover - exercised when bleak missing
        raise BleakNotInstalledError() from exc
    return BleakClient


async def read_gatt_char(device_address: str, char_uuid: str) -> bytes:
    """Read a GATT characteristic as raw bytes."""
    BleakClient = _bleak_client()
    async with BleakClient(device_address) as client:
        return await client.read_gatt_char(char_uuid)


async def write_gatt_char(
    device_address: str,
    char_uuid: str,
    data: bytes,
    *,
    response: bool = True,
) -> None:
    """Write bytes to a GATT characteristic (e.g. notify peripheral of ack)."""
    BleakClient = _bleak_client()
    async with BleakClient(device_address) as client:
        await client.write_gatt_char(char_uuid, data, response=response)
