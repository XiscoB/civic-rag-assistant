"""Pure-Python Reciprocal Rank Fusion (RRF) with transparent per-stage score breakdown."""

from __future__ import annotations

from collections.abc import Sequence

from civic_rag.models import RetrievalMode, RetrievalResult, SearchHit


def fuse_rrf(
    vector_hits: Sequence[SearchHit],
    bm25_hits: Sequence[SearchHit],
    *,
    k: int = 60,
    top_k: int = 5,
    mode: RetrievalMode = "hybrid",
) -> list[RetrievalResult]:
    """Fuse ranked semantic and lexical candidate lists via Reciprocal Rank Fusion.

    Formula:
        RRF(d) = sum_{list in active_lists} (1 / (k + rank(d)))

    Tie-breaking order (deterministic):
        1. Higher `rrf_score`
        2. Higher `vector_score` (if available)
        3. Higher `bm25_score` (if available)
        4. Lower `chunk_id`
    """
    if k <= 0:
        raise ValueError(f"RRF constant k must be > 0, got {k}")
    if top_k <= 0:
        return []

    by_chunk: dict[int, dict[str, object]] = {}

    for hit in vector_hits:
        entry = by_chunk.setdefault(
            hit.chunk_id,
            {
                "hit": hit,
                "vector_score": None,
                "vector_rank": None,
                "bm25_score": None,
                "bm25_rank": None,
                "rrf_score": 0.0,
            },
        )
        entry["vector_score"] = hit.score
        entry["vector_rank"] = hit.rank
        entry["rrf_score"] = float(entry["rrf_score"]) + (1.0 / (k + hit.rank))

    for hit in bm25_hits:
        entry = by_chunk.setdefault(
            hit.chunk_id,
            {
                "hit": hit,
                "vector_score": None,
                "vector_rank": None,
                "bm25_score": None,
                "bm25_rank": None,
                "rrf_score": 0.0,
            },
        )
        entry["bm25_score"] = hit.score
        entry["bm25_rank"] = hit.rank
        entry["rrf_score"] = float(entry["rrf_score"]) + (1.0 / (k + hit.rank))

    results: list[RetrievalResult] = []
    for entry in by_chunk.values():
        hit = entry["hit"]
        assert isinstance(hit, SearchHit)
        results.append(
            RetrievalResult(
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                title=hit.title,
                doc_family=hit.doc_family,
                year=hit.year,
                vigente=hit.vigente,
                page=hit.page,
                section=hit.section,
                chunk_index=hit.chunk_index,
                content=hit.content,
                vector_score=entry["vector_score"],  # type: ignore[arg-type]
                vector_rank=entry["vector_rank"],  # type: ignore[arg-type]
                bm25_score=entry["bm25_score"],  # type: ignore[arg-type]
                bm25_rank=entry["bm25_rank"],  # type: ignore[arg-type]
                rrf_score=round(float(entry["rrf_score"]), 8),
                retrieval_mode=mode,
            )
        )

    results.sort(
        key=lambda r: (
            -r.rrf_score,
            -(r.vector_score if r.vector_score is not None else -1.0),
            -(r.bm25_score if r.bm25_score is not None else -1.0),
            r.chunk_id,
        )
    )
    return results[:top_k]
