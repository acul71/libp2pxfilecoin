from __future__ import annotations

from pathlib import Path

import pytest

from gateway.handoff import HandoffPayload, load_handoff, save_handoff


def test_save_load_roundtrip(tmp_path: Path) -> None:
    p = tmp_path / "h.json"
    payload = HandoffPayload(
        multiaddr="/ip4/127.0.0.1/tcp/9000/p2p/12D3KooWTest",
        source="test",
        note="n",
        extra={"trace_hint": "x"},
    )
    save_handoff(p, payload)
    loaded = load_handoff(p)
    assert loaded.multiaddr == payload.multiaddr
    assert loaded.source == "test"
    assert loaded.extra.get("trace_hint") == "x"


def test_from_dict_requires_multiaddr() -> None:
    with pytest.raises(ValueError):
        HandoffPayload.from_dict({})
