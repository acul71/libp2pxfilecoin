#!/usr/bin/env python3
"""Raspberry Pi: read handoff JSON from a BLE GATT characteristic (needs bleak).

Customize --char-uuid to match your peripheral. See docs/ble_gateway_examples.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from gateway.handoff import HandoffPayload, save_handoff
from gateway.ble_gatt import read_handoff_json_sync


def main() -> None:
    parser = argparse.ArgumentParser(description="BLE handoff reader (Raspberry Pi + bleak)")
    parser.add_argument("--device", required=True, help="BLE MAC, e.g. AA:BB:CC:DD:EE:FF")
    parser.add_argument(
        "--char-uuid",
        required=True,
        help="GATT characteristic UUID (value = UTF-8 JSON with multiaddr)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/ble_handoff.json"),
        help="Output JSON path",
    )
    args = parser.parse_args()
    try:
        data = read_handoff_json_sync(args.device, args.char_uuid)
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from exc
    payload = HandoffPayload.from_dict(data)
    save_handoff(args.out, payload)
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
