from __future__ import annotations

from cli.run_agent import (
    _execute_after_commit,
    _make_execution_adapter,
    _make_execution_request,
)


def test_make_execution_request_defaults_for_lotus() -> None:
    request = _make_execution_request(
        backend="lotus",
        action="",
        agreement_hash="agreement-1",
        execute_address="",
    )
    assert request.action == "chain_head"
    assert request.payload["agreement_hash"] == "agreement-1"


def test_make_execution_request_defaults_for_fevm() -> None:
    request = _make_execution_request(
        backend="fevm",
        action="",
        agreement_hash="agreement-2",
        execute_address="0xabc",
    )
    assert request.action == "get_balance"
    assert request.payload["address"] == "0xabc"


def test_execute_after_commit_mock_backend() -> None:
    adapter = _make_execution_adapter(backend="mock")
    result = _execute_after_commit(
        adapter=adapter,
        backend="mock",
        action="mock_action",
        agreement_hash="agreement-3",
        execute_address="",
    )
    assert result is not None
    assert result.ok is True
    assert result.backend == "mock"
    assert result.tx_id == "mock-mock_action"
