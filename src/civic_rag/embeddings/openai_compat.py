"""Server-side OpenAI-compatible remote embedding provider with bounded retries."""

from __future__ import annotations

import time
from collections.abc import Sequence

import httpx

from civic_rag.embeddings.base import EmbeddingError, validate_embeddings


class OpenAICompatEmbeddingProvider:
    """Calls any OpenAI-compatible `/embeddings` endpoint using server-side `.env` credentials."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        dimensions: int,
        batch_size: int = 16,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.5,
        client: httpx.Client | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("EMBEDDING_API_BASE_URL must be configured for openai_compatible mode.")
        if not api_key.strip():
            raise ValueError("EMBEDDING_API_KEY must be configured for openai_compatible mode.")

        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._batch_size = max(1, batch_size)
        self._timeout = timeout_seconds
        self._max_retries = max(1, max_retries)
        self._backoff_base = backoff_base_seconds
        self._external_client = client

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model

    def _request_batch(self, client: httpx.Client, batch: list[str]) -> list[list[float]]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/embeddings"
        last_error: Exception | None = None

        for attempt in range(self._max_retries):
            try:
                response = client.post(
                    url,
                    headers=headers,
                    json={"model": self._model, "input": batch},
                )
                if response.status_code in {429, 500, 502, 503, 504} and attempt < self._max_retries - 1:
                    time.sleep(self._backoff_base * (2**attempt))
                    continue
                response.raise_for_status()
                payload = response.json()
                data = payload.get("data")
                if not isinstance(data, list):
                    raise EmbeddingError("Unexpected OpenAI-compatible embeddings payload: missing 'data'.")
                sorted_items = sorted(data, key=lambda item: item.get("index", 0))
                raw_vectors = [item["embedding"] for item in sorted_items]
                return validate_embeddings(
                    raw_vectors,
                    expected_count=len(batch),
                    expected_dimensions=self._dimensions,
                    provider_label=f"OpenAICompat({self._model})",
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self._max_retries - 1:
                    time.sleep(self._backoff_base * (2**attempt))
                    continue
                break

        raise EmbeddingError(
            f"OpenAI-compatible embedding request failed after {self._max_retries} attempts: {last_error}"
        ) from last_error

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts in batches against the configured remote endpoint."""
        items = list(texts)
        if not items:
            return []

        results: list[list[float]] = []
        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=self._timeout)
        try:
            for start in range(0, len(items), self._batch_size):
                batch = items[start : start + self._batch_size]
                results.extend(self._request_batch(client, batch))
        finally:
            if owns_client:
                client.close()
        return results

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        return self.embed_texts([text])[0]
