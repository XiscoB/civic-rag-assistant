"""Unit tests for GroundedRAGService: evidence gate, citation validation, abstention, and escalation."""

from __future__ import annotations

from civic_rag.generation import GroundedRAGService
from civic_rag.llm import DeterministicMockLLMProvider
from civic_rag.models import ConversationTurn, QueryRequest, RetrievalResult


class StubRetriever:
    """Deterministic retriever returning preconfigured chunks."""

    def __init__(self, chunks: list[RetrievalResult]) -> None:
        self._chunks = chunks
        self.queries: list[str] = []

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        only_active: bool = True,
        mode: str = "hybrid",
    ) -> list[RetrievalResult]:
        self.queries.append(query)
        k = top_k or 5
        return [c.model_copy(update={"retrieval_mode": mode}) for c in self._chunks[:k]]


def _sample_chunk(
    chunk_id: int = 10,
    *,
    vector_score: float = 0.72,
    rrf_score: float = 0.032,
) -> RetrievalResult:
    return RetrievalResult(
        chunk_id=chunk_id,
        document_id=2,
        title="Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026)",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        vigente=True,
        page=2,
        section="Artículo 4. Cuota tributaria y tarifas 2026",
        chunk_index=4,
        content="Zona A: 45,00 euros por metro lineal y año. Placa homologada: 35,00 euros.",
        vector_score=vector_score,
        vector_rank=1,
        bm25_score=0.75,
        bm25_rank=1,
        rrf_score=rrf_score,
        retrieval_mode="hybrid",
    )


def test_grounded_happy_path_returns_verified_citations_and_no_escalation() -> None:
    chunk = _sample_chunk(10)
    llm = DeterministicMockLLMProvider(
        fixed_payload={
            "answer": (
                "La tarifa vigente en Zona A es de 45,00 euros/metro lineal/año "
                "[Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026), Artículo 4. Cuota tributaria y tarifas 2026, pág. 2]."
            ),
            "cited_chunk_ids": [10],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.94,
        }
    )
    service = GroundedRAGService(retriever=StubRetriever([chunk]), llm_provider=llm)  # type: ignore[arg-type]
    resp = service.query(QueryRequest(question="¿Cuánto cuesta el vado en Zona A?"))

    assert resp.grounded is True
    assert resp.abstained is False
    assert resp.escalation_draft is None
    assert len(resp.citations) == 1
    assert resp.citations[0].chunk_id == 10
    assert "pág. 2" in resp.citations[0].label


def test_pre_generation_evidence_gate_abstains_without_calling_llm() -> None:
    weak_chunk = _sample_chunk(10, vector_score=0.25, rrf_score=0.025)
    llm = DeterministicMockLLMProvider()
    service = GroundedRAGService(
        retriever=StubRetriever([weak_chunk]),  # type: ignore[arg-type]
        llm_provider=llm,
        min_evidence_vector_score=0.42,
    )
    resp = service.query(QueryRequest(question="¿Hay subvención para aerotermia?"))

    assert resp.abstained is True
    assert resp.grounded is False
    assert resp.citations == []
    assert resp.escalation_draft is not None
    assert "Hacienda" in resp.escalation_draft.suggested_department
    assert llm.call_count == 0


def test_fabricated_chunk_id_triggers_mandatory_abstention_and_escalation() -> None:
    chunk = _sample_chunk(10)
    llm = DeterministicMockLLMProvider(
        fixed_payload={
            "answer": "La tarifa es de 99 euros según el artículo 99.",
            "cited_chunk_ids": [9999],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.95,
        }
    )
    service = GroundedRAGService(retriever=StubRetriever([chunk]), llm_provider=llm)  # type: ignore[arg-type]
    resp = service.query(QueryRequest(question="¿Cuánto cuesta el vado?"))

    assert resp.grounded is False
    assert resp.abstained is True
    assert resp.citations == []
    assert resp.escalation_draft is not None
    assert "9999" in (resp.abstention_reason or "")


def test_non_abstained_with_empty_citations_is_rejected() -> None:
    chunk = _sample_chunk(10)
    llm = DeterministicMockLLMProvider(
        fixed_payload={
            "answer": "Creo que cuesta unos 45 euros.",
            "cited_chunk_ids": [],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.85,
        }
    )
    service = GroundedRAGService(retriever=StubRetriever([chunk]), llm_provider=llm)  # type: ignore[arg-type]
    resp = service.query(QueryRequest(question="¿Cuánto cuesta el vado?"))

    assert resp.grounded is False
    assert resp.abstained is True
    assert resp.escalation_draft is not None


def test_malformed_llm_json_falls_back_safely_to_abstention() -> None:
    chunk = _sample_chunk(10)
    llm = DeterministicMockLLMProvider(fixed_raw_response="Lo siento, aquí no hay JSON.")
    service = GroundedRAGService(retriever=StubRetriever([chunk]), llm_provider=llm)  # type: ignore[arg-type]
    resp = service.query(QueryRequest(question="¿Cuánto cuesta el vado?"))

    assert resp.grounded is False
    assert resp.abstained is True
    assert resp.citations == []
    assert resp.escalation_draft is not None


def test_low_confidence_grounded_answer_attaches_escalation_draft() -> None:
    chunk = _sample_chunk(10)
    llm = DeterministicMockLLMProvider(
        fixed_payload={
            "answer": "La tarifa de Zona A es de 45,00 euros.",
            "cited_chunk_ids": [10],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.42,
        }
    )
    service = GroundedRAGService(
        retriever=StubRetriever([chunk]),  # type: ignore[arg-type]
        llm_provider=llm,
        low_confidence_threshold=0.55,
    )
    resp = service.query(QueryRequest(question="¿Cuánto cuesta el vado?"))

    assert resp.grounded is True
    assert resp.abstained is False
    assert "Fuentes:" in resp.answer  # auto-appended citation traceability
    assert resp.escalation_draft is not None
    assert resp.escalation_draft.priority == "normal"


def test_short_followup_question_enriches_retrieval_query_with_recent_history() -> None:
    chunk = _sample_chunk(10)
    retriever = StubRetriever([chunk])
    llm = DeterministicMockLLMProvider(
        fixed_payload={
            "answer": "La tarifa en Zona A es de 45,00 euros/m lineal/año [Vados 2026, Art. 4, pág. 2].",
            "cited_chunk_ids": [10],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.91,
        }
    )
    service = GroundedRAGService(retriever=retriever, llm_provider=llm)  # type: ignore[arg-type]
    resp = service.query(
        QueryRequest(
            question="entonces que vale un precio en la zona A?",
            conversation_history=[
                ConversationTurn(
                    role="user",
                    content="Quiero poner un vado permanente en Zona A",
                )
            ],
        )
    )
    assert resp.grounded is True
    assert "vado permanente" in retriever.queries[-1].lower()
