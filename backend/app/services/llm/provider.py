"""Interfaccia unica verso i modelli linguistici (ADR-004)."""

import json
from typing import Any, Protocol

import httpx


class LLMError(Exception):
    pass


class LLMProvider(Protocol):
    model: str

    async def complete_json(
        self, system: str, data: Any, schema: dict[str, Any]
    ) -> dict[str, Any]: ...


class OllamaProvider:
    def __init__(self, base_url: str, model: str, timeout: float = 180) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/api/chat"
        self._timeout = timeout

    async def complete_json(self, system: str, data: Any, schema: dict[str, Any]) -> dict[str, Any]:
        body = {
            "model": self.model,
            "stream": False,
            "think": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 1},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(self._url, json=body)
                response.raise_for_status()
            result = json.loads(response.json()["message"]["content"])
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise LLMError(f"{type(error).__name__}") from error
        if not isinstance(result, dict):
            raise LLMError("Risposta non valida")
        return result
