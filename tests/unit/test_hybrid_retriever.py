"""Unit tests for HybridRetriever routing, validity filtering, and score breakdown."""

from __future__ import annotations

from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.models import SearchHit
from civic_rag.retrieval import HybridRetriever


class FakeSearchRepository:
    """Stub repository recording calls and filtering hits by `only_active`."""

    def __init__(self, vector_hits: list[SearchHit], bm25_hits: list[SearchHit]) -> None:
        self._vector_hits = vector_hits
        self._bm25_hits = bm25_hits
        self.vector_calls: list[dict[str, object]] = []
        self.bm25_calls: list[dict[str, object]] = []

    def search_vector(
        self,
        query_embedding: list[float],
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        self.vector_calls.append({"top_k": top_k, "only_active": only_active})
        hits = [h for h in self._vector_hits if (not only_active or h.vigente)]
        return [h.model_copy(update={"rank": i}) for i, h in enumerate(hits[:top_k], start=1)]

    def search_bm25(
        self,
        query_text: str,
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        self.bm25_calls.append({"query": query_text, "top_k": top_k, "only_active": only_active})
        hits = [h for h in self._bm25_hits if (not only_active or h.vigente)]
        return [h.model_copy(update={"rank": i}) for i, h in enumerate(hits[:top_k], start=1)]


def _make_hit(chunk_id: int, year: int, vigente: bool, score: float) -> SearchHit:
    return SearchHit(
        chunk_id=chunk_id,
        document_id=year,
        title=f"Ordenanza Vados {year}",
        doc_family="ordenanza_fiscal_vados",
        year=year,
        vigente=vigente,
        page=2,
        section="Artículo 4. Tarifas",
        chunk_index=3,
        content=f"Tarifas del año {year}",
        score=score,
        rank=1,
    )


def test_hybrid_retriever_defaults_to_active_only_and_supports_historical() -> None:
    old_2025 = _make_hit(101, year=2025, vigente=False, score=0.95)
    new_2026 = _make_hit(202, year=2026, vigente=True, score=0.90)
    repo = FakeSearchRepository(vector_hits=[old_2025, new_2026], bm25_hits=[old_2025, new_2026])
    retriever = HybridRetriever(
        repository=repo,  # type: ignore[arg-type]
        embedding_provider=DeterministicHashEmbeddingProvider(dimensions=16),
    )

    active_results = retriever.retrieve("tarifa vado")
    assert [r.chunk_id for r in active_results] == [202]
    assert all(r.vigente for r in active_results)
    assert repo.vector_calls[-1]["only_active"] is True
    assert repo.bm25_calls[-1]["only_active"] is True

    historical_results = retriever.retrieve("tarifa vado", only_active=False)
    assert {r.chunk_id for r in historical_results} == {101, 202}
    assert repo.vector_calls[-1]["only_active"] is False


def test_hybrid_retriever_respects_vector_and_bm25_modes() -> None:
    hit = _make_hit(202, year=2026, vigente=True, score=0.88)
    repo = FakeSearchRepository(vector_hits=[hit], bm25_hits=[hit])
    retriever = HybridRetriever(
        repository=repo,  # type: ignore[arg-type]
        embedding_provider=DeterministicHashEmbeddingProvider(dimensions=16),
    )

    vec_only = retriever.retrieve("vado", mode="vector")
    assert len(repo.vector_calls) == 1
    assert len(repo.bm25_calls) == 0
    assert vec_only[0].vector_score == 0.88
    assert vec_only[0].bm25_score is None
    assert vec_only[0].retrieval_mode == "vector"

    bm25_only = retriever.retrieve("vado", mode="bm25")
    assert len(repo.vector_calls) == 1
    assert len(repo.bm25_calls) == 1
    assert bm25_only[0].vector_score is None
    assert bm25_only[0].bm25_score == 0.88
    assert bm25_only[0].retrieval_mode == "bm25"


def test_empty_query_returns_empty_without_calling_repository() -> None:
    repo = FakeSearchRepository(vector_hits=[], bm25_hits=[])
    retriever = HybridRetriever(
        repository=repo,  # type: ignore[arg-type]
        embedding_provider=DeterministicHashEmbeddingProvider(dimensions=16),
    )
    assert retriever.retrieve("   ") == []
    assert repo.vector_calls == []
    assert repo.bm25_calls == []
