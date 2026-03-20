from __future__ import annotations

import json
from unittest.mock import patch

from ai_agent.llm_client import LLMStudioClient, OpenAICompatibleLLMClient
from cli.run_agent import _make_llm_client


def test_make_llm_client_lmstudio() -> None:
    client = _make_llm_client(
        "lmstudio",
        base_url="http://localhost:1234/v1",
        model="local-model",
        api_key="",
        timeout_s=5.0,
    )
    assert isinstance(client, LLMStudioClient)


def test_openai_compatible_client_parses_json_response() -> None:
    client = OpenAICompatibleLLMClient(
        base_url="http://localhost:1234/v1",
        model="local-model",
    )

    class _Response:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def read(self) -> bytes:
            return json.dumps(self._payload).encode("utf-8")

        def __enter__(self) -> "_Response":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
            return None

    payload = {
        "choices": [
            {
                "message": {
                    "content": '{"phase":"COUNTER","payload":{"counter_terms":{"latency_ms_max":450,"reliability_min":0.97,"privacy_level":"high"}}}'
                }
            }
        ]
    }
    with patch("ai_agent.llm_client.urlopen", return_value=_Response(payload)):
        out = client.complete_json('{"hello":"world"}')
    assert out["phase"] == "COUNTER"
    assert "payload" in out
