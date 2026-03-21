# BLE gateway / proxy examples (Raspberry Pi & Termux)

This matches the maintainer stance in [py-libp2p discussion #1291](https://github.com/libp2p/py-libp2p/discussions/1291) (formerly issue #1290): **BLE stays outside** `py-libp2p`; a small **gateway** talks BLE, then hands off a normal **multiaddr** (and optional metadata) so your **`py-libp2p` host** dials over TCP/QUIC/WebSocket as usual.

**Implementation in this repo:**

- **`src/ble/`** — BLE central role: GATT read/write, scan, UTF-8 JSON handoff parsing (`bleak` optional: `pip install -e '.[ble]'`).
- **`src/gateway/`** — Handoff file schema + CLI that composes `ble` for mock/read/scan.

CLI: `arena-ble-gateway` (after `pip install -e .`; add `[ble]` for real radio).

## Architecture (one sentence)

`BLE peripheral/phone` ↔ `gateway (Python + bleak or OS BLE)` → writes/IPC **handoff JSON** → `py-libp2p` `host.connect(multiaddr)` → negotiation streams.

## Raspberry Pi (recommended lab setup)

Typical stack:

1. **BlueZ** enabled (`bluetoothctl` works).
2. Python **3.11+** (3.13 if you align with this repo).
3. Optional BLE: `pip install -e '.[ble]'` or `pip install bleak` (see `examples/ble_gateway/requirements-optional.txt`).

### Flow A — Mock handoff (no BLE radio needed)

Useful to validate the **libp2p half** before debugging BLE.

```bash
cd /path/to/libp2pxfilecoin
PYTHONPATH=src .venv/bin/python examples/ble_gateway/handoff_mock.py \
  --multiaddr "/ip4/192.168.1.10/tcp/9000/p2p/12D3KooW..." \
  --out artifacts/ble_handoff.json

# Then run client against that multiaddr (or jq it):
PYTHONPATH=src .venv/bin/python -m cli.run_agent client \
  --destination "$(python -c "import json; print(json.load(open('artifacts/ble_handoff.json'))['multiaddr'])")" \
  --counter
```

Replace the multiaddr with your real peer (another Pi, laptop, or phone on LAN).

Find the peripheral MAC with **`arena-ble-gateway ble-scan`** (or `PYTHONPATH=src python -m ble`) after installing `bleak`.

### Flow B — BLE → handoff file (real hardware)

1. Flash/configure a **BLE peripheral** (or phone app) that exposes a GATT characteristic whose value is **UTF-8 JSON** like:

   ```json
   {"multiaddr": "/ip4/.../tcp/.../p2p/12D3KooW...", "trace_hint": "optional"}
   ```

2. On the Pi, run the stub that uses `bleak` to connect and read that payload (edit UUIDs in the script to match your peripheral).

```bash
pip install -r examples/ble_gateway/requirements-optional.txt
PYTHONPATH=src .venv/bin/python examples/ble_gateway/handoff_ble_rpi.py \
  --device "AA:BB:CC:DD:EE:FF" \
  --char-uuid "0000fff1-0000-1000-8000-00805f9b34fb" \
  --out artifacts/ble_handoff.json
```

3. Same as Flow A: pass `multiaddr` from the JSON into `cli.run_agent client`.

**Security note:** treat BLE payload as **untrusted**. Validate format, pin expected device identity out-of-band, and prefer **short-lived** rendezvous tokens; then run Noise/TLS as usual after `connect`.

## Termux (Android) + `py-libp2p`

Termux can run **Python and `py-libp2p`** for TCP/QUIC paths, but **BLE from Termux is unreliable**:

- Android BLE APIs expect a **Java/Kotlin** app; `bleak` under pure Termux often **lacks permissions / stable adapter access** unless you use extra tooling or a rooted/device-specific setup.
- Practical pattern: **do BLE on a dedicated app or on a Raspberry Pi gateway**, and give Termux only the **multiaddr** (QR, paste, or local HTTP to the gateway on loopback).

### Minimal Termux check (libp2p only, no BLE)

```bash
pkg install python python-pip
pip install "libp2p @ git+https://github.com/libp2p/py-libp2p.git@<pin>"
# Copy handoff JSON from another device, or type multiaddr:
export DEST='/ip4/.../tcp/.../p2p/12D3KooW...'
python -m cli.run_agent client --destination "$DEST"
```

Use the same repo layout (`PYTHONPATH=src`) if you git-clone this project into Termux storage.

## Files in this repo

| Location | Role |
| --- | --- |
| `src/ble/` | GATT read/write, BLE scan, `parse_handoff_json_bytes` / `read_handoff_json` |
| `src/ble/__main__.py` | `python -m ble` — quick scan (needs `bleak`) |
| `src/gateway/handoff.py` | `HandoffPayload`, `save_handoff` / `load_handoff` |
| `src/gateway/ble_gatt.py` | Re-exports `ble.handoff_io` for older imports |
| `src/gateway/cli.py` | `arena-ble-gateway`: `mock`, `ble-read`, `ble-scan`, `show` |
| `examples/ble_gateway/handoff_mock.py` | Example script (no BLE). |
| `examples/ble_gateway/handoff_ble_rpi.py` | Pi + `bleak` example (`--char-uuid`). |
| `examples/ble_gateway/requirements-optional.txt` | Optional `bleak` dependency. |

## Relationship to native BLE transport

A future **native** BLE transport inside `py-libp2p` would be a **separate** effort. Until then, **gateway/proxy** is the supported integration path.
