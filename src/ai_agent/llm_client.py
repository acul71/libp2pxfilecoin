"""Pluggable LLM client definitions for negotiator backend selection."""

from __future__ import annotations

import json
from typing import Any
from urllib.request import Request, urlopen


class MockLLMClient:
    """
    Deterministic mock LLM client for local tests and demos.

    Strategy:
    - If incoming terms satisfy basic thresholds, return COMMIT.
    - Otherwise return COUNTER with policy-aligned terms.
    """

    def complete_json(self, prompt: str) -> dict[str, Any]:
        payload = json.loads(prompt)
        local_policy = payload["context"]["local_policy"]
        incoming_terms = payload["context"]["incoming_terms"]

        incoming_latency = int(incoming_terms.get("latency_ms_max", 999999))
        incoming_reliability = float(incoming_terms.get("reliability_min", 0.0))

        if (
            incoming_latency <= int(local_policy["latency_ms_max"])
            and incoming_reliability >= float(local_policy["reliability_min"])
        ):
            return {"phase": "COMMIT", "payload": {"accept": True}}

        return {
            "phase": "COUNTER",
            "payload": {
                "counter_terms": {
                    "latency_ms_max": int(local_policy["latency_ms_max"]),
                    "reliability_min": float(local_policy["reliability_min"]),
                    "privacy_level": str(local_policy["privacy_level"]),
                }
            },
        }


class OpenAICompatibleLLMClient:
    """Generic OpenAI-compatible chat completion client."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_s = timeout_s

    def complete_json(self, prompt: str) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a negotiation engine. Output valid JSON only "
                        "matching the requested schema."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        request = Request(
            f"{self.base_url}/chat/completions",
            data=data,
            headers=headers,
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))

        content = (
            payload.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "{}")
        )
        return self._parse_json(content)

    def _parse_json(self, text: str) -> dict[str, Any]:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Robustness fallback: try to recover JSON object from mixed output.
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                return json.loads(text[start : end + 1])
            raise


class LLMStudioClient(OpenAICompatibleLLMClient):
    """LLM Studio local endpoint client (OpenAI-compatible)."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:1234/v1",
        model: str = "local-model",
        api_key: str = "",
        timeout_s: float = 30.0,
    ) -> None:
        super().__init__(
            base_url=base_url,
            model=model,
            api_key=api_key,
            timeout_s=timeout_s,
        )
