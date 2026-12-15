"""Deterministic offline embedding provider for unit tests and CI."""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections.abc import Sequence

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalize_tokens(text: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    ascii_text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(ascii_text)


class DeterministicHashEmbeddingProvider:
    """Feature-hashing deterministic embedding provider (zero external dependencies).

    Produces L2-normalized vectors of exact configured dimensionality where texts sharing
    Spanish/ASCII tokens yield high cosine similarity, making offline retrieval tests realistic.
    """

    def __init__(self, *, dimensions: int = 1024, model: str = "deterministic-hash-mock") -> None:
        if dimensions < 8:
            raise ValueError(f"dimensions must be >= 8, got {dimensions}")
        self._dimensions = dimensions
        self._model = model

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def model_name(self) -> str:
        return self._model

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dimensions
        tokens = _normalize_tokens(text)
        if not tokens:
            vec[0] = 1.0
            return vec

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)
