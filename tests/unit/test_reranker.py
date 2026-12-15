"""Unit tests for lightweight optional rerankers (heuristic and LLM fallback)."""

from __future__ import annotations

from civic_rag.llm import DeterministicMockLLMProvider
from civic_rag.models import RetrievalResult
from civic_rag.retrieval import heuristic_rerank, llm_rerank


def _chunk(
    chunk_id: int,
    *,
    section: str,
    content: str,
    rrf: float,
    vector: float,
) -> RetrievalResult:
    return RetrievalResult(
        chunk_id=chunk_id,
        document_id=1,
        title="Ordenanza Fiscal de Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        vigente=True,
        page=2,
        section=section,
        chunk_index=chunk_id,
        content=content,
        vector_score=vector,
        vector_rank=1,
        bm25_score=0.5,
        bm25_rank=1,
        rrf_score=rrf,
        retrieval_mode="hybrid",
    )


def test_heuristic_reranker_promotes_exact_section_and_term_match() -> None:
    generic = _chunk(
        1,
        section="Artículo 1. Objeto",
        content="Objeto general de la ordenanza municipal del ejercicio 2026.",
        rrf=0.031,
        vector=0.60,
    )
    exact = _chunk(
        2,
        section="Artículo 4. Cuota tributaria y tarifas 2026",
        content="Zona A: 45,00 euros por metro lineal y año. Placa homologada: 35,00 euros.",
        rrf=0.030,
        vector=0.59,
    )

    reranked = heuristic_rerank(
        "tarifa cuota tributaria zona A metro lineal 2026",
        [generic, exact],
        top_k=2,
    )
    assert reranked[0].chunk_id == 2
    assert all(r.rerank_score is not None and 0.0 <= r.rerank_score <= 1.0 for r in reranked)
    assert (reranked[0].rerank_score or 0.0) > (reranked[1].rerank_score or 0.0)


def test_llm_reranker_scores_and_falls_back_gracefully() -> None:
    c1 = _chunk(1, section="Art. 1", content="Texto general", rrf=0.031, vector=0.6)
    c2 = _chunk(2, section="Art. 4", content="Tarifa Zona A 45 euros", rrf=0.030, vector=0.58)

    mock_llm = DeterministicMockLLMProvider(fixed_payload={"scores": {"1": 0.2, "2": 0.95}})
    ranked = llm_rerank("tarifa zona A", [c1, c2], llm_provider=mock_llm, top_k=2)
    assert [r.chunk_id for r in ranked] == [2, 1]
    assert ranked[0].rerank_score == 0.95

    broken_llm = DeterministicMockLLMProvider(fixed_raw_response="not valid json at all")
    fallback = llm_rerank("tarifa zona A", [c1, c2], llm_provider=broken_llm, top_k=2)
    assert len(fallback) == 2
    assert all(r.rerank_score is not None for r in fallback)
