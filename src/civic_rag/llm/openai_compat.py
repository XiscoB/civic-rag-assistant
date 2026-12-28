"""Server-side OpenAI-compatible LLM provider with adaptive parameter omission and retries."""

from __future__ import annotations

import time
from typing import Any

import httpx

from civic_rag.llm.base import LLMError, parse_json_defensive

_ADAPTIVE_OPTIONAL_PARAMS = ("temperature", "response_format")


class OpenAICompatLLMProvider:
    """Calls any OpenAI-compatible `/chat/completions` endpoint via server-side `.env` credentials.

    Handles reasoning and strict models that reject `temperature` or `response_format` with
    HTTP 400 by automatically omitting the rejected parameter, retrying immediately without
    consuming backoff attempts, and remembering the omission for subsequent calls.
    """

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float | None = 0.0,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.5,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("LLM_API_BASE_URL must be configured for openai_compatible mode.")
        if not api_key.strip():
            raise ValueError("LLM_API_KEY must be configured for openai_compatible mode.")

        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._temperature = temperature
        self._timeout = timeout_seconds
        self._max_retries = max(1, max_retries)
        self._backoff_base = backoff_base_seconds
        self._external_client = client
        self._omitted_params: set[str] = set()

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def omitted_params(self) -> frozenset[str]:
        return frozenset(self._omitted_params)

    def _build_payload(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if self._temperature is not None and "temperature" not in self._omitted_params:
            payload["temperature"] = self._temperature
        if "response_format" not in self._omitted_params:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/chat/completions"
        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=self._timeout)
        last_error: Exception | None = None

        try:
            for attempt in range(self._max_retries):
                try:
                    response = self._post_with_param_fallback(
                        client,
                        url,
                        headers,
                        system_prompt,
                        user_prompt,
                    )
                    if (
                        response.status_code in {429, 500, 502, 503, 504}
                        and attempt < self._max_retries - 1
                    ):
                        time.sleep(self._backoff_base * (2**attempt))
                        continue
                    response.raise_for_status()
                    data = response.json()
                    choices = data.get("choices")
                    if not isinstance(choices, list) or not choices:
                        raise LLMError("OpenAI-compatible response missing 'choices'.")
                    content = choices[0].get("message", {}).get("content", "")
                    return parse_json_defensive(str(content))
                except httpx.TimeoutException as exc:
                    raise LLMError(
                        "OpenAI-compatible chat request timed out "
                        f"after {self._timeout:.0f}s: {exc}"
                    ) from exc
                except httpx.HTTPError as exc:
                    last_error = exc
                    if attempt < self._max_retries - 1:
                        time.sleep(self._backoff_base * (2**attempt))
                        continue
                    break
        finally:
            if owns_client:
                client.close()

        raise LLMError(
            f"OpenAI-compatible chat request failed after {self._max_retries} attempts: {last_error}"
        ) from last_error

    def _post_with_param_fallback(
        self,
        client: httpx.Client,
        url: str,
        headers: dict[str, str],
        system_prompt: str,
        user_prompt: str,
    ) -> httpx.Response:
        """Send request and immediately strip rejected optional params on HTTP 400."""
        payload = self._build_payload(system_prompt, user_prompt)
        response = client.post(url, headers=headers, json=payload)

        for _ in range(len(_ADAPTIVE_OPTIONAL_PARAMS)):
            if response.status_code != 400:
                return response
            body_lower = (response.text or "").lower()
            dropped_any = False
            for param in _ADAPTIVE_OPTIONAL_PARAMS:
                if param in payload and param in body_lower:
                    self._omitted_params.add(param)
                    dropped_any = True
            if not dropped_any:
                return response
            payload = self._build_payload(system_prompt, user_prompt)
            response = client.post(url, headers=headers, json=payload)

        return response

    def check_health(self) -> bool:
        """Verify server-side endpoint configuration is present and reachable."""
        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=5.0)
        try:
            response = client.get(
                f"{self._base_url}/models",
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            return response.status_code < 500
        except httpx.HTTPError:
            return False
        finally:
            if owns_client:
                client.close()
