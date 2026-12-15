"""Factory helper to instantiate the configured embedding provider."""

from __future__ import annotations

from civic_rag.config import Settings
from civic_rag.embeddings.base import EmbeddingProvider
from civic_rag.embeddings.mock import DeterministicHashEmbeddingProvider
from civic_rag.embeddings.ollama import OllamaEmbeddingProvider
from civic_rag.embeddings.openai_compat import OpenAICompatEmbeddingProvider


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Create the embedding provider specified in application settings."""
    if settings.embedding_provider == "ollama":
        return OllamaEmbeddingProvider(
            base_url=settings.ollama_base_url,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if settings.embedding_provider == "openai_compatible":
        return OpenAICompatEmbeddingProvider(
            base_url=settings.embedding_api_base_url,
            api_key=settings.embedding_api_key,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if settings.embedding_provider == "mock":
        return DeterministicHashEmbeddingProvider(
            dimensions=settings.embedding_dimensions,
        )
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")
