"""Local zero-cost Ollama LLM provider (/api/chat with structured JSON output)."""

from __future__ import annotations

from typing import Any

import httpx

from civic_rag.llm.base import LLMError, parse_json_defensive


class OllamaLLMProvider:
    """Calls a local Ollama server's `/api/chat` endpoint with JSON output enforcement."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:7b-instruct",
        temperature: float | None = 0.0,
        timeout_seconds: float = 60.0,
        num_ctx: int = 8192,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._temperature = temperature
        self._timeout = timeout_seconds
        self._num_ctx = num_ctx
        self._external_client = client

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        options: dict[str, Any] = {"num_ctx": self._num_ctx}
        if self._temperature is not None:
            options["temperature"] = self._temperature

        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": options,
        }

        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=self._timeout)
        try:
            response = client.post(f"{self._base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            raise LLMError(
                f"Ollama chat request failed ({self._base_url}, model={self._model}): {exc}"
            ) from exc
        finally:
            if owns_client:
                client.close()

        message = data.get("message")
        content = message.get("content", "") if isinstance(message, dict) else ""
        return parse_json_defensive(str(content))

    def check_health(self) -> bool:
        """Check whether Ollama is reachable and has the configured model installed."""
        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=5.0)
        try:
            response = client.get(f"{self._base_url}/api/tags")
            response.raise_for_status()
            models = response.json().get("models", [])
            names = {str(m.get("name", "")) for m in models if isinstance(m, dict)}
            return self._model in names or f"{self._model}:latest" in names
        except (httpx.HTTPError, ValueError):
            return False
        finally:
            if owns_client:
                client.close()
