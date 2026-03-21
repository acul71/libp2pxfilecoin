"""CLI: write or read BLE handoff JSON for use with ``cli.run_agent client``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .handoff import HandoffPayload, load_handoff, save_handoff
from .ble_gatt import read_handoff_json_sync


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="BLE gateway handoff: write/read multiaddr JSON for py-libp2p client",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_mock = sub.add_parser("mock", help="Write handoff from CLI (no Bluetooth)")
    p_mock.add_argument("--multiaddr", required=True, help="Full libp2p multiaddr")
    p_mock.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/ble_handoff.json"),
        help="Output path",
    )
    p_mock.add_argument("--note", default="mock", help="Optional note field")

    p_ble = sub.add_parser("ble-read", help="Read JSON from BLE GATT (needs bleak + hardware)")
    p_ble.add_argument("--device", required=True, help="BLE MAC, e.g. AA:BB:CC:DD:EE:FF")
    p_ble.add_argument(
        "--char-uuid",
        required=True,
        help="GATT characteristic UUID (UTF-8 JSON with multiaddr)",
    )
    p_ble.add_argument(
        "--out",
        type=Path,
        default=Path("artifacts/ble_handoff.json"),
        help="Output path",
    )

    p_show = sub.add_parser("show", help="Print multiaddr from an existing handoff file")
    p_show.add_argument("path", type=Path, default=Path("artifacts/ble_handoff.json"), nargs="?")

    args = parser.parse_args(argv)

    if args.cmd == "mock":
        payload = HandoffPayload(
            multiaddr=args.multiaddr,
            source="mock_ble_gateway",
            note=args.note,
        )
        out = save_handoff(args.out, payload)
        print(f"Wrote {out}", file=sys.stderr)
        print(payload.multiaddr)
        return

    if args.cmd == "ble-read":
        data = read_handoff_json_sync(args.device, args.char_uuid)
        payload = HandoffPayload.from_dict({**data, "source": data.get("source", "bleak_gateway")})
        out = save_handoff(args.out, payload)
        print(f"Wrote {out}", file=sys.stderr)
        print(payload.multiaddr)
        return

    if args.cmd == "show":
        payload = load_handoff(args.path)
        print(payload.multiaddr)
        return

    raise SystemExit(2)


if __name__ == "__main__":
    main()
