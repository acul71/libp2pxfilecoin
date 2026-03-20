"""Adapters to execute outcomes on Filecoin-backed infrastructure.

Two integration paths are supported:
- FEVM/EVM-style execution through `web3.py`
- Lotus native JSON-RPC calls for Filecoin node APIs
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any
from urllib.request import Request, urlopen


@dataclass(slots=True)
class ExecutionRequest:
    """Normalized execution request produced by negotiation output."""

    action: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ExecutionResult:
    """Execution response shape used by the negotiation runtime."""

    ok: bool
    backend: str
    tx_id: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""


class FevmAdapter:
    """FEVM adapter using `web3.py` for EVM-compatible interactions."""

    def __init__(
        self,
        rpc_url: str,
        *,
        chain_id: int | None = None,
        private_key: str | None = None,
    ) -> None:
        self.rpc_url = rpc_url
        self.chain_id = chain_id
        self.private_key = private_key
        self._w3: Any | None = None

    @property
    def w3(self) -> Any:
        if self._w3 is not None:
            return self._w3
        try:
            from web3 import Web3  # type: ignore
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(
                "web3.py is required for FEVM adapter. Install with `pip install web3`."
            ) from exc
        self._w3 = Web3(Web3.HTTPProvider(self.rpc_url))
        return self._w3

    def get_balance(self, address: str) -> int:
        return int(self.w3.eth.get_balance(address))

    def send_native_transfer(
        self,
        from_address: str,
        to_address: str,
        value_wei: int,
        *,
        gas: int = 21_000,
        gas_price_wei: int | None = None,
    ) -> ExecutionResult:
        if not self.private_key:
            return ExecutionResult(
                ok=False,
                backend="fevm",
                error="private_key is required for signed transfer",
            )

        nonce = self.w3.eth.get_transaction_count(from_address)
        tx: dict[str, Any] = {
            "from": from_address,
            "to": to_address,
            "value": value_wei,
            "gas": gas,
            "nonce": nonce,
        }
        if gas_price_wei is not None:
            tx["gasPrice"] = gas_price_wei
        if self.chain_id is not None:
            tx["chainId"] = self.chain_id

        signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        tx_hash_hex = self.w3.to_hex(tx_hash)
        return ExecutionResult(ok=True, backend="fevm", tx_id=tx_hash_hex, data={"tx": tx})

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute a normalized request via FEVM backend."""
        if request.action == "get_balance":
            address = str(request.payload["address"])
            balance = self.get_balance(address)
            return ExecutionResult(ok=True, backend="fevm", data={"balance_wei": balance})

        if request.action == "native_transfer":
            return self.send_native_transfer(
                from_address=str(request.payload["from"]),
                to_address=str(request.payload["to"]),
                value_wei=int(request.payload["value_wei"]),
                gas=int(request.payload.get("gas", 21_000)),
                gas_price_wei=(
                    int(request.payload["gas_price_wei"])
                    if "gas_price_wei" in request.payload
                    else None
                ),
            )

        return ExecutionResult(
            ok=False,
            backend="fevm",
            error=f"Unsupported FEVM action: {request.action}",
        )


class LotusRpcAdapter:
    """Lotus JSON-RPC adapter for native Filecoin node methods."""

    def __init__(self, rpc_url: str, token: str | None = None, timeout_s: float = 15.0) -> None:
        self.rpc_url = rpc_url
        self.token = token
        self.timeout_s = timeout_s
        self._request_id = 0

    def _rpc_call(self, method: str, params: list[Any] | None = None) -> dict[str, Any]:
        self._request_id += 1
        body = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
            "params": params or [],
        }
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        request = Request(self.rpc_url, data=data, headers=headers, method="POST")
        with urlopen(request, timeout=self.timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if payload.get("error"):
            raise RuntimeError(f"Lotus RPC error on {method}: {payload['error']}")
        return payload

    def chain_head(self) -> dict[str, Any]:
        payload = self._rpc_call("Filecoin.ChainHead")
        return dict(payload["result"])

    def mpool_push_message(
        self,
        from_addr: str,
        to_addr: str,
        value_attofil: str,
        *,
        method: int = 0,
        params_b64: str = "",
    ) -> ExecutionResult:
        message = {
            "Version": 0,
            "To": to_addr,
            "From": from_addr,
            "Nonce": 0,
            "Value": value_attofil,
            "GasLimit": 0,
            "GasFeeCap": "0",
            "GasPremium": "0",
            "Method": method,
            "Params": params_b64,
        }
        payload = self._rpc_call("Filecoin.MpoolPushMessage", [message, None])
        cid = payload["result"]["/"] if isinstance(payload["result"], dict) else str(payload["result"])
        return ExecutionResult(ok=True, backend="lotus", tx_id=cid, data={"message": message})

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        if request.action == "chain_head":
            result = self.chain_head()
            return ExecutionResult(ok=True, backend="lotus", data={"head": result})

        if request.action == "mpool_push_message":
            return self.mpool_push_message(
                from_addr=str(request.payload["from"]),
                to_addr=str(request.payload["to"]),
                value_attofil=str(request.payload["value_attofil"]),
                method=int(request.payload.get("method", 0)),
                params_b64=str(request.payload.get("params_b64", "")),
            )

        return ExecutionResult(
            ok=False,
            backend="lotus",
            error=f"Unsupported Lotus action: {request.action}",
        )
