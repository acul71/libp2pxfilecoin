from __future__ import annotations

from execution.filecoin_adapter import ExecutionRequest, ExecutionResult
from execution.lifecycle import SettlementLifecycle, SettlementProfile


class _MockAdapter:
    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        return ExecutionResult(ok=True, backend="mock", tx_id="tx-123", data={"action": request.action})


def test_settlement_lifecycle_success_with_evidence() -> None:
    lifecycle = SettlementLifecycle(SettlementProfile(backend="mock", retries=1))
    result = lifecycle.run(
        adapter=_MockAdapter(),
        request=ExecutionRequest(action="mock_action", payload={}),
        trace_id="trace-lifecycle-1",
    )
    assert result.ok is True
    assert result.execution_result is not None
    assert result.evidence_id


def test_settlement_lifecycle_preflight_blocks_invalid_action() -> None:
    lifecycle = SettlementLifecycle(SettlementProfile(backend="mock"))
    result = lifecycle.run(
        adapter=_MockAdapter(),
        request=ExecutionRequest(action="native_transfer", payload={}),
        trace_id="trace-lifecycle-2",
    )
    assert result.ok is False
    assert "not allowed" in result.error
