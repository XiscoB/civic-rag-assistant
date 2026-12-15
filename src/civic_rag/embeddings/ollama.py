"""Local zero-cost Ollama embedding provider (/api/embed)."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from civic_rag.embeddings.base import EmbeddingError, validate_embeddings


class OllamaEmbeddingProvider:
    """Calls a local Ollama server's `/api/embed` endpoint in configurable batches."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "bge-m3",
        dimensions: int = 1024,
        batch_size: int = 16,
        timeout_seconds: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._dimensions = dimensions
        self._batch_size = max(1, batch_size)
        self._timeout = timeout_seconds
        self._external_client = client

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a sequence of passages or queries via Ollama `/api/embed`."""
        items = list(texts)
        if not items:
            return []

        results: list[list[float]] = []
        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(timeout=self._timeout)
        try:
            for start in range(0, len(items), self._batch_size):
                batch = items[start : start + self._batch_size]
                try:
                    response = client.post(
                        f"{self._base_url}/api/embed",
                        json={"model": self._model, "input": batch},
                    )
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise EmbeddingError(
                        f"Ollama embedding request failed ({self._base_url}, model={self._model}): {exc}"
                    ) from exc

                payload = response.json()
                raw_vectors = payload.get("embeddings")
                if not isinstance(raw_vectors, list):
                    raise EmbeddingError(
                        "Unexpected Ollama /api/embed response payload: missing 'embeddings' list."
                    )

                results.extend(
                    validate_embeddings(
                        raw_vectors,
                        expected_count=len(batch),
                        expected_dimensions=self._dimensions,
                        provider_label=f"Ollama({self._model})",
                    )
                )
        finally:
            if owns_client:
                client.close()

        return results

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""
        return self.embed_texts([text])[0]
