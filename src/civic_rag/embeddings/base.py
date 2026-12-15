"""Base embedding provider protocol, errors, and vector validation utilities."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class EmbeddingError(RuntimeError):
    """Raised when an embedding provider fails to compute vectors."""


class EmbeddingDimensionMismatchError(EmbeddingError):
    """Raised when a provider returns vectors with unexpected dimensionality."""


class EmbeddingProvider(Protocol):
    """Clean provider interface decoupled from specific model hosts."""

    @property
    def dimensions(self) -> int: ...

    @property
    def model_name(self) -> str: ...

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def validate_embeddings(
    vectors: Sequence[Sequence[float]],
    *,
    expected_count: int,
    expected_dimensions: int,
    provider_label: str,
) -> list[list[float]]:
    """Validate batch size and vector dimensions, failing fast on mismatch."""
    if len(vectors) != expected_count:
        raise EmbeddingError(
            f"{provider_label} returned {len(vectors)} vectors for {expected_count} input texts."
        )

    validated: list[list[float]] = []
    for idx, vec in enumerate(vectors):
        if len(vec) != expected_dimensions:
            raise EmbeddingDimensionMismatchError(
                f"{provider_label} returned vector[{idx}] with dimension {len(vec)}, "
                f"expected {expected_dimensions}."
            )
        validated.append([float(x) for x in vec])
    return validated
