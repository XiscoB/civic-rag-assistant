"""Hybrid retriever combining PostgreSQL pgvector similarity, Spanish FTS, and RRF."""

from __future__ import annotations

from civic_rag.db.repository import DocumentRepository
from civic_rag.embeddings.base import EmbeddingProvider
from civic_rag.models import RetrievalMode, RetrievalResult, SearchHit
from civic_rag.retrieval.rrf import fuse_rrf


class HybridRetriever:
    """Executes pre-filtered active-only (or historical) hybrid, vector, or BM25 retrieval."""

    def __init__(
        self,
        *,
        repository: DocumentRepository,
        embedding_provider: EmbeddingProvider,
        top_k_vector: int = 10,
        top_k_bm25: int = 10,
        top_k_final: int = 5,
        rrf_k: int = 60,
    ) -> None:
        self._repository = repository
        self._embedding_provider = embedding_provider
        self._top_k_vector = top_k_vector
        self._top_k_bm25 = top_k_bm25
        self._top_k_final = top_k_final
        self._rrf_k = rrf_k

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        only_active: bool = True,
        mode: RetrievalMode = "hybrid",
    ) -> list[RetrievalResult]:
        """Retrieve ranked municipal document chunks with transparent per-stage scores."""
        cleaned = query.strip()
        if not cleaned:
            return []

        final_k = top_k if top_k is not None else self._top_k_final
        if final_k <= 0:
            return []

        vector_hits: list[SearchHit] = []
        bm25_hits: list[SearchHit] = []

        if mode in ("hybrid", "vector"):
            query_embedding = self._embedding_provider.embed_query(cleaned)
            vector_k = max(self._top_k_vector, final_k)
            vector_hits = self._repository.search_vector(
                query_embedding,
                top_k=vector_k,
                only_active=only_active,
            )

        if mode in ("hybrid", "bm25"):
            bm25_k = max(self._top_k_bm25, final_k)
            bm25_hits = self._repository.search_bm25(
                cleaned,
                top_k=bm25_k,
                only_active=only_active,
            )

        return fuse_rrf(
            vector_hits,
            bm25_hits,
            k=self._rrf_k,
            top_k=final_k,
            mode=mode,
        )
