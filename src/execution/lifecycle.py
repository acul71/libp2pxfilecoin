"""Execution settlement lifecycle helpers for Filecoin backends."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import time
from typing import Any

from .filecoin_adapter import ExecutionRequest, ExecutionResult


@dataclass(slots=True)
class SettlementProfile:
    backend: str
    retries: int = 0
    timeout_s: float = 15.0
    rollback_behavior: str = "none"


@dataclass(slots=True)
class LifecycleResult:
    ok: bool
    backend: str
    phase_results: list[dict[str, Any]] = field(default_factory=list)
    execution_result: ExecutionResult | None = None
    evidence_id: str = ""
    error: str = ""


class SettlementLifecycle:
    """Run preflight->execute->confirm/finality->evidence_record lifecycle."""

    def __init__(self, profile: SettlementProfile) -> None:
        self.profile = profile

    def run(
        self,
        *,
        adapter: Any | None,
        request: ExecutionRequest,
        trace_id: str,
    ) -> LifecycleResult:
        phase_results: list[dict[str, Any]] = []
        preflight = self._preflight(request)
        phase_results.append(preflight)
        if not preflight["ok"]:
            return LifecycleResult(
                ok=False,
                backend=self.profile.backend,
                phase_results=phase_results,
                error=preflight["reason"],
            )

        if adapter is None:
            return LifecycleResult(
                ok=False,
                backend=self.profile.backend,
                phase_results=phase_results,
                error="adapter is required for execution lifecycle",
            )

        attempt = 0
        exec_result: ExecutionResult | None = None
        while attempt <= self.profile.retries:
            attempt += 1
            exec_result = adapter.execute(request)
            phase_results.append(
                {
                    "phase": "execute",
                    "attempt": attempt,
                    "ok": exec_result.ok,
                    "tx_id": exec_result.tx_id,
                    "error": exec_result.error,
                }
            )
            if exec_result.ok:
                break

        if exec_result is None:
            return LifecycleResult(
                ok=False,
                backend=self.profile.backend,
                phase_results=phase_results,
                error="execution did not run",
            )
        if not exec_result.ok:
            return LifecycleResult(
                ok=False,
                backend=self.profile.backend,
                phase_results=phase_results,
                execution_result=exec_result,
                error=exec_result.error or "execution failed",
            )

        confirm = self._confirm(exec_result)
        phase_results.append(confirm)
        evidence_id = self._evidence_id(
            trace_id=trace_id,
            tx_id=exec_result.tx_id,
            action=request.action,
        )
        phase_results.append({"phase": "evidence_record", "ok": True, "evidence_id": evidence_id})
        return LifecycleResult(
            ok=confirm["ok"],
            backend=self.profile.backend,
            phase_results=phase_results,
            execution_result=exec_result,
            evidence_id=evidence_id,
            error="" if confirm["ok"] else confirm.get("reason", "finality check failed"),
        )

    def _preflight(self, request: ExecutionRequest) -> dict[str, Any]:
        allowlist = {
            "none": {"mock_action"},
            "mock": {"mock_action"},
            "fevm": {"get_balance", "native_transfer"},
            "lotus": {"chain_head", "mpool_push_message"},
        }
        allowed = allowlist.get(self.profile.backend, set())
        if request.action not in allowed:
            return {
                "phase": "preflight_check",
                "ok": False,
                "reason": f"action not allowed for backend {self.profile.backend}",
            }
        return {"phase": "preflight_check", "ok": True, "timeout_s": self.profile.timeout_s}

    def _confirm(self, result: ExecutionResult) -> dict[str, Any]:
        # Minimal deterministic finality check for now.
        final = bool(result.ok and (result.tx_id or result.data))
        return {
            "phase": "confirm_finality",
            "ok": final,
            "confirmed_at_ms": int(time.time() * 1000),
            "reason": "" if final else "missing tx/data",
        }

    def _evidence_id(self, *, trace_id: str, tx_id: str, action: str) -> str:
        material = f"{trace_id}|{self.profile.backend}|{action}|{tx_id}"
        return sha256(material.encode("utf-8")).hexdigest()
