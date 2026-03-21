"""BLE device discovery (optional ``bleak``)."""

from __future__ import annotations

from dataclasses import dataclass

from .errors import BleakNotInstalledError


@dataclass(frozen=True)
class BleDeviceInfo:
    """Minimal metadata for a discovered peripheral."""

    address: str
    name: str | None
    rssi: int | None = None


def _bleak_scanner():
    try:
        from bleak import BleakScanner
    except ImportError as exc:  # pragma: no cover
        raise BleakNotInstalledError() from exc
    return BleakScanner


async def scan_devices(
    *,
    timeout: float = 5.0,
) -> list[BleDeviceInfo]:
    """
    Discover nearby BLE devices for ``timeout`` seconds.

    Returns a list of :class:`BleDeviceInfo` (order is adapter-dependent).
    """
    BleakScanner = _bleak_scanner()
    devices = await BleakScanner.discover(timeout=timeout)
    out: list[BleDeviceInfo] = []
    for d in devices:
        rssi = getattr(d, "rssi", None)
        out.append(
            BleDeviceInfo(
                address=d.address,
                name=d.name,
                rssi=int(rssi) if rssi is not None else None,
            )
        )
    return out
