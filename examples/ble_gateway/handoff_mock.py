#!/usr/bin/env python3
"""Example: write handoff JSON without Bluetooth (same as ``arena-ble-gateway mock``)."""

from __future__ import annotations

import argparse
from pathlib import Path

from gateway.handoff import HandoffPayload, save_handoff


def main() -> None:
    parser = argparse.ArgumentParser(description="Mock BLE gateway handoff writer")
    parser.add_argument("--multiaddr", required=True, help="Full libp2p multiaddr")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/ble_handoff.json"),
        help="Output JSON path",
    )
    parser.add_argument("--note", type=str, default="mock_ble_gateway")
    args = parser.parse_args()
    save_handoff(
        args.out,
        HandoffPayload(multiaddr=args.multiaddr.strip(), source="mock_ble_gateway", note=args.note),
    )
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
