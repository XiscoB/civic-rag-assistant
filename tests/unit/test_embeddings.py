"""Unit tests for embedding providers, batching, retries, and dimension validation."""

from __future__ import annotations

import math

import httpx
import pytest

from civic_rag.embeddings import (
    DeterministicHashEmbeddingProvider,
    EmbeddingDimensionMismatchError,
    EmbeddingError,
    OllamaEmbeddingProvider,
    OpenAICompatEmbeddingProvider,
)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_deterministic_mock_provider_reproducible_and_normalized() -> None:
    provider = DeterministicHashEmbeddingProvider(dimensions=64)
    v1 = provider.embed_query("tarifa vado permanente 2026")
    v2 = provider.embed_query("tarifa vado permanente 2026")
    v_related = provider.embed_query("vado permanente tarifa")
    v_unrelated = provider.embed_query("subvención piscina municipal aerotermia")

    assert len(v1) == 64
    assert v1 == v2
    assert math.sqrt(sum(x * x for x in v1)) == pytest.approx(1.0, abs=1e-6)
    assert _cosine(v1, v_related) > _cosine(v1, v_unrelated)


def test_ollama_provider_batches_and_validates_dimensions() -> None:
    calls: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        body = httpx.Response(200, content=request.content).json()
        calls.append(body)
        batch = body["input"]
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3, 0.4] for _ in batch]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaEmbeddingProvider(
        base_url="http://ollama.test:11434",
        model="bge-m3",
        dimensions=4,
        batch_size=2,
        client=client,
    )
    vectors = provider.embed_texts(["uno", "dos", "tres"])
    assert len(vectors) == 3
    assert len(calls) == 2
    assert all(len(v) == 4 for v in vectors)


def test_ollama_provider_raises_on_dimension_mismatch() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaEmbeddingProvider(
        base_url="http://ollama.test:11434",
        model="bge-m3",
        dimensions=8,
        client=client,
    )
    with pytest.raises(EmbeddingDimensionMismatchError):
        provider.embed_query("vado")


def test_openai_compat_provider_retries_on_429_and_succeeds() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": "rate_limited"})
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0, 0.0, 0.0]},
                    {"index": 0, "embedding": [1.0, 0.0, 0.0, 0.0]},
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatEmbeddingProvider(
        base_url="https://api.example.test/v1",
        api_key="test-key",
        model="text-embedding-3-small",
        dimensions=4,
        max_retries=2,
        backoff_base_seconds=0.0,
        client=client,
    )
    vectors = provider.embed_texts(["first", "second"])
    assert attempts == 2
    assert vectors == [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]


def test_openai_compat_requires_server_side_credentials() -> None:
    with pytest.raises(ValueError):
        OpenAICompatEmbeddingProvider(
            base_url="",
            api_key="secret",
            model="m",
            dimensions=8,
        )
    with pytest.raises(ValueError):
        OpenAICompatEmbeddingProvider(
            base_url="https://api.example.test/v1",
            api_key="",
            model="m",
            dimensions=8,
        )


def test_ollama_provider_wraps_network_errors() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaEmbeddingProvider(
        base_url="http://ollama.test:11434",
        model="bge-m3",
        dimensions=4,
        client=client,
    )
    with pytest.raises(EmbeddingError):
        provider.embed_query("hola")
