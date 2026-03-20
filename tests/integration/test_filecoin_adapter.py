from __future__ import annotations

import json
from unittest.mock import patch

from execution.filecoin_adapter import ExecutionRequest, FevmAdapter, LotusRpcAdapter


def test_fevm_adapter_returns_error_without_private_key() -> None:
    adapter = FevmAdapter("http://localhost:8545")
    result = adapter.execute(
        ExecutionRequest(
            action="native_transfer",
            payload={"from": "0xabc", "to": "0xdef", "value_wei": 1},
        )
    )
    assert result.ok is False
    assert "private_key" in result.error


def test_fevm_adapter_import_error_is_explicit() -> None:
    adapter = FevmAdapter("http://localhost:8545")
    with patch.dict("sys.modules", {"web3": None}):
        try:
            _ = adapter.w3
            assert False, "Expected RuntimeError when web3 is missing"
        except RuntimeError as exc:
            assert "web3.py is required" in str(exc)


def test_lotus_chain_head_execute_with_mocked_response() -> None:
    adapter = LotusRpcAdapter("http://localhost:1234/rpc/v0", token="abc")

    class _Response:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def read(self) -> bytes:
            return json.dumps(self._payload).encode("utf-8")

        def __enter__(self) -> "_Response":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
            return None

    with patch(
        "execution.filecoin_adapter.urlopen",
        return_value=_Response({"jsonrpc": "2.0", "id": 1, "result": {"Height": 123}}),
    ):
        result = adapter.execute(ExecutionRequest(action="chain_head"))
        assert result.ok is True
        assert result.backend == "lotus"
        assert result.data["head"]["Height"] == 123


def test_lotus_mpool_push_message_execute_with_mocked_response() -> None:
    adapter = LotusRpcAdapter("http://localhost:1234/rpc/v0")

    class _Response:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def read(self) -> bytes:
            return json.dumps(self._payload).encode("utf-8")

        def __enter__(self) -> "_Response":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
            return None

    with patch(
        "execution.filecoin_adapter.urlopen",
        return_value=_Response({"jsonrpc": "2.0", "id": 1, "result": {"/": "bafy2bz..."}}),
    ):
        result = adapter.execute(
            ExecutionRequest(
                action="mpool_push_message",
                payload={"from": "f1from", "to": "f1to", "value_attofil": "1000"},
            )
        )
        assert result.ok is True
        assert result.tx_id == "bafy2bz..."
