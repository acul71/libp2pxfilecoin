"""``python -m ble`` — quick BLE scan (needs ``bleak`` + adapter)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from .errors import BleakNotInstalledError
from .scan import scan_devices


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="BLE scan (bleak)")
    p.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Scan duration in seconds (default: 5)",
    )
    args = p.parse_args(argv)
    try:
        devices = asyncio.run(scan_devices(timeout=args.timeout))
    except BleakNotInstalledError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2) from exc
    for d in devices:
        name = d.name or "(no name)"
        rssi = f" rssi={d.rssi}" if d.rssi is not None else ""
        print(f"{d.address}\t{name}{rssi}")


if __name__ == "__main__":
    main()
