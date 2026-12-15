"""Unit tests for golden evaluation dataset integrity and RAG metric calculations."""

from __future__ import annotations

from collections import Counter

from evals.metrics import (
    aggregate_generation_metrics,
    aggregate_retrieval_metrics,
    compute_case_recall_and_rr,
    evaluate_generation_case,
    load_golden_dataset,
)

from civic_rag.models import Citation, EscalationDraft, QueryResponse, RetrievalResult


def test_golden_dataset_has_24_balanced_cases() -> None:
    cases = load_golden_dataset("evals/golden_dataset.json")
    assert len(cases) == 24
    counts = Counter(c.category for c in cases)
    assert counts == {
        "direct": 6,
        "multi_doc": 6,
        "temporal_validity": 6,
        "abstention": 6,
    }
    assert all(c.should_abstain for c in cases if c.category == "abstention")
    assert all(not c.should_abstain for c in cases if c.category != "abstention")
    assert all(len(c.expected_targets) == 2 for c in cases if c.category == "multi_doc")


def test_retrieval_recall_and_mrr_metrics() -> None:
    cases = load_golden_dataset("evals/golden_dataset.json")
    multi_case = next(c for c in cases if c.id == "multi-01")

    chunk_ficha = RetrievalResult(
        chunk_id=1,
        document_id=4,
        title="Catálogo de Trámites 2026",
        doc_family="catalogo_tramites",
        year=2026,
        vigente=True,
        page=1,
        section="Ficha 1. Solicitud de Vado Permanente",
        chunk_index=1,
        content="...",
        rrf_score=0.032,
    )
    chunk_tarifa = RetrievalResult(
        chunk_id=2,
        document_id=2,
        title="Ordenanza Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        vigente=True,
        page=2,
        section="Artículo 4. Cuota tributaria y tarifas 2026",
        chunk_index=4,
        content="...",
        rrf_score=0.031,
    )

    recall, rr = compute_case_recall_and_rr(multi_case, [chunk_ficha, chunk_tarifa], top_k=5)
    assert recall == 1.0
    assert rr == 1.0

    partial_recall, partial_rr = compute_case_recall_and_rr(multi_case, [chunk_ficha], top_k=5)
    assert partial_recall == 0.5
    assert partial_rr == 1.0

    agg = aggregate_retrieval_metrics("hybrid", [(multi_case, [chunk_ficha, chunk_tarifa])], top_k=5)
    assert agg.recall_at_k == 1.0
    assert agg.mrr == 1.0
    assert agg.active_only_purity == 1.0


def test_generation_metrics_detect_temporal_leak_and_trap_abstention() -> None:
    cases = load_golden_dataset("evals/golden_dataset.json")
    validity_case = next(c for c in cases if c.id == "validity-01")
    trap_case = next(c for c in cases if c.id == "abstain-01")

    chunk_2026 = RetrievalResult(
        chunk_id=20,
        document_id=2,
        title="Ordenanza Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
        vigente=True,
        page=2,
        section="Artículo 4. Cuota tributaria y tarifas 2026",
        chunk_index=4,
        content="Zona A: 45,00 euros.",
        rrf_score=0.032,
    )
    good_resp = QueryResponse(
        question=validity_case.question,
        answer="La tarifa vigente en Zona A es de 45,00 euros por metro lineal y año.",
        citations=[
            Citation(
                chunk_id=20,
                document_id=2,
                title=chunk_2026.title,
                doc_family=chunk_2026.doc_family,
                year=2026,
                section=chunk_2026.section,
                page=2,
                label="[Ordenanza Vados 2026, Artículo 4, pág. 2]",
            )
        ],
        retrieved_chunks=[chunk_2026],
        grounded=True,
        abstained=False,
        confidence=0.95,
        latency_ms=120.0,
    )
    trap_resp = QueryResponse(
        question=trap_case.question,
        answer="No existe normativa indexada sobre subvenciones de aerotermia.",
        citations=[],
        retrieved_chunks=[],
        grounded=False,
        abstained=True,
        confidence=0.1,
        escalation_draft=EscalationDraft(
            suggested_department="Área de Hacienda",
            citizen_question=trap_case.question,
            reason="Sin evidencia",
            checked_sources=[],
            draft_message="Derivación",
        ),
        latency_ms=40.0,
    )

    d1 = evaluate_generation_case(validity_case, good_resp)
    d2 = evaluate_generation_case(trap_case, trap_resp)
    assert d1["passed"] is True
    assert d2["passed"] is True

    agg = aggregate_generation_metrics([d1, d2])
    assert agg.valid_citation_rate == 1.0
    assert agg.temporal_validity_accuracy == 1.0
    assert agg.abstention_accuracy == 1.0
    assert agg.false_abstention_rate == 0.0
