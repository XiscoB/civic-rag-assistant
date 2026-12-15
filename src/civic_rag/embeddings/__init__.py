"""Pluggable embedding provider abstractions and implementations."""

from civic_rag.embeddings.base import (
    EmbeddingDimensionMismatchError,
    EmbeddingError,
    EmbeddingProvider,
    validate_embeddings,
)
from civic_rag.embeddings.factory import create_embedding_provider
from civic_rag.embeddings.mock import DeterministicHashEmbeddingProvider
from civic_rag.embeddings.ollama import OllamaEmbeddingProvider
from civic_rag.embeddings.openai_compat import OpenAICompatEmbeddingProvider

__all__ = [
    "DeterministicHashEmbeddingProvider",
    "EmbeddingDimensionMismatchError",
    "EmbeddingError",
    "EmbeddingProvider",
    "OllamaEmbeddingProvider",
    "OpenAICompatEmbeddingProvider",
    "create_embedding_provider",
    "validate_embeddings",
]
