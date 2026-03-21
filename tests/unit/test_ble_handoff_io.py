"""Unit tests for :mod:`ble.handoff_io` (no hardware, no bleak required)."""

from __future__ import annotations

import pytest

from ble.errors import BlePayloadError
from ble.handoff_io import parse_handoff_json_bytes


def test_parse_handoff_json_bytes_ok() -> None:
    raw = b' {"multiaddr": "/ip4/127.0.0.1/tcp/9000/p2p/12D3KooWX"} \n'
    d = parse_handoff_json_bytes(raw)
    assert d["multiaddr"] == "/ip4/127.0.0.1/tcp/9000/p2p/12D3KooWX"


def test_parse_handoff_json_bytes_not_object() -> None:
    with pytest.raises(BlePayloadError):
        parse_handoff_json_bytes(b'"string"')


def test_parse_handoff_json_bytes_invalid_json() -> None:
    with pytest.raises(BlePayloadError):
        parse_handoff_json_bytes(b"not json")
