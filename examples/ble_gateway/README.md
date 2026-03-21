# BLE gateway handoff examples

See **[docs/ble_gateway_examples.md](../../docs/ble_gateway_examples.md)** for Raspberry Pi and Termux usage.

Quick mock (no Bluetooth):

```bash
# From repo root, with venv activated:
PYTHONPATH=src .venv/bin/python examples/ble_gateway/handoff_mock.py \
  --multiaddr "/ip4/127.0.0.1/tcp/9000/p2p/12D3KooWYourPeerIdHere" \
  --out artifacts/ble_handoff.json
```

Then run your libp2p client using the `multiaddr` in that JSON.
