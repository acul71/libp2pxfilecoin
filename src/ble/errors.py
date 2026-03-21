"""BLE module errors (optional ``bleak`` dependency)."""

from __future__ import annotations


class BleakNotInstalledError(RuntimeError):
    """Raised when an operation needs ``bleak`` but it is not installed."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(
            message
            or "bleak is required. Install: pip install bleak"
            "  (or: pip install -e '.[ble]')",
        )


class BlePayloadError(ValueError):
    """Invalid UTF-8 JSON payload from a GATT characteristic."""
