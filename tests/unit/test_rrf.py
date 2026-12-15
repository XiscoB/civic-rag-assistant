"""Unit tests for Reciprocal Rank Fusion (RRF) math and score breakdown."""

from __future__ import annotations

import pytest

from civic_rag.models import SearchHit
from civic_rag.retrieval.rrf import fuse_rrf


def _hit(chunk_id: int, rank: int, score: float, *, vigente: bool = True) -> SearchHit:
    return SearchHit(
        chunk_id=chunk_id,
        document_id=1,
        title="Ordenanza Fiscal de Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        vigente=vigente,
        page=2,
        section=f"Artículo {chunk_id}",
        chunk_index=chunk_id,
        content=f"Contenido del chunk {chunk_id}",
        score=score,
        rank=rank,
    )


def test_rrf_boosts_chunk_present_in_both_vector_and_bm25() -> None:
    vector_hits = [_hit(10, rank=1, score=0.92), _hit(20, rank=2, score=0.88)]
    bm25_hits = [_hit(20, rank=1, score=0.75), _hit(30, rank=2, score=0.60)]

    fused = fuse_rrf(vector_hits, bm25_hits, k=60, top_k=5, mode="hybrid")
    assert [r.chunk_id for r in fused] == [20, 10, 30]

    top = fused[0]
    expected_20 = round(1.0 / 62 + 1.0 / 61, 8)
    assert top.rrf_score == pytest.approx(expected_20)
    assert top.vector_score == pytest.approx(0.88)
    assert top.vector_rank == 2
    assert top.bm25_score == pytest.approx(0.75)
    assert top.bm25_rank == 1

    # Single-leg hit retains None for the missing leg
    assert fused[1].chunk_id == 10
    assert fused[1].bm25_score is None
    assert fused[1].bm25_rank is None
    assert fused[2].chunk_id == 30
    assert fused[2].vector_score is None
    assert fused[2].vector_rank is None


def test_rrf_handles_empty_lexical_leg() -> None:
    vector_hits = [_hit(1, rank=1, score=0.81), _hit(2, rank=2, score=0.72)]
    fused = fuse_rrf(vector_hits, [], k=60, top_k=5, mode="hybrid")
    assert [r.chunk_id for r in fused] == [1, 2]
    assert all(r.bm25_score is None and r.bm25_rank is None for r in fused)


def test_rrf_deterministic_tie_breaking_and_top_k() -> None:
    vector_hits = [_hit(1, rank=1, score=0.80)]
    bm25_hits = [_hit(2, rank=1, score=0.90)]
    fused = fuse_rrf(vector_hits, bm25_hits, k=60, top_k=1)
    assert len(fused) == 1
    assert fused[0].chunk_id == 1  # vector_score tie-breaker wins over missing vector_score


def test_rrf_invalid_k_raises() -> None:
    with pytest.raises(ValueError):
        fuse_rrf([], [], k=0)
