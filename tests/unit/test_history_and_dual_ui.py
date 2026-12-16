"""Offline unit and FastAPI contract tests for persistent query history, escalation tickets, and review workflow."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from tests.unit.test_api import FullInMemoryRepository

from civic_rag.api import AppContainer, create_app
from civic_rag.asr import DisabledASRProvider
from civic_rag.config import Settings
from civic_rag.db import InMemoryQueryHistoryRepository
from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.generation import GroundedRAGService
from civic_rag.ingestion import IngestionService
from civic_rag.llm import DeterministicMockLLMProvider
from civic_rag.models import DocumentMetadata
from civic_rag.retrieval import HybridRetriever


def _build_history_client(*, kiosk_only: bool = False) -> TestClient:
    settings = Settings(
        embedding_provider="mock",
        embedding_dimensions=64,
        llm_provider="mock",
        min_evidence_vector_score=0.20,
        kiosk_only=kiosk_only,
    )
    repo = FullInMemoryRepository()
    history_repo = InMemoryQueryHistoryRepository()
    embedder = DeterministicHashEmbeddingProvider(dimensions=64)
    llm = DeterministicMockLLMProvider()
    ingestion = IngestionService(repository=repo, embedding_provider=embedder)
    retriever = HybridRetriever(repository=repo, embedding_provider=embedder)
    rag = GroundedRAGService(
        retriever=retriever,
        llm_provider=llm,
        min_evidence_vector_score=0.20,
    )
    container = AppContainer(
        settings=settings,
        repository=repo,
        embedding_provider=embedder,
        llm_provider=llm,
        ingestion_service=ingestion,
        retriever=retriever,
        rag_service=rag,
        asr_provider=DisabledASRProvider(),
        history_repository=history_repo,
    )
    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf").read_bytes()
    ingestion.ingest_pdf_bytes(
        pdf_2026,
        metadata=DocumentMetadata(
            title="Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026)",
            doc_family="ordenanza_fiscal_vados",
            year=2026,
            source_filename="ordenanza_fiscal_vados_2026.pdf",
        ),
    )
    return TestClient(create_app(container))


def test_query_auto_logging_escalation_ticket_idempotency_and_staff_review() -> None:
    client = _build_history_client()

    # 1. Grounded citizen query
    r_ok = client.post(
        "/api/query",
        json={
            "question": "¿Cuál es la tarifa anual del vado permanente en Zona A?",
            "channel": "citizen_kiosk",
        },
    )
    assert r_ok.status_code == 200
    ok_body = r_ok.json()
    assert ok_body["grounded"] is True
    assert ok_body["query_id"] == 1

    # 2. Out-of-scope abstention query
    r_trap = client.post(
        "/api/query",
        json={
            "question": "¿Hay subvenciones municipales para instalar aerotermia?",
            "channel": "citizen_kiosk",
        },
    )
    assert r_trap.status_code == 200
    trap_body = r_trap.json()
    assert trap_body["abstained"] is True
    assert trap_body["query_id"] == 2

    # 3. Citizen submits escalation -> ticket code ESC-YYYY-0002 generated idempotently
    esc_1 = client.post(
        "/api/history/2/escalate",
        json={"citizen_name": "Ana Demo", "citizen_contact": "ana@ejemplo.es"},
    )
    assert esc_1.status_code == 200
    ticket = esc_1.json()["ticket_code"]
    assert ticket.startswith("ESC-")
    assert ticket.endswith("-0002")
    assert esc_1.json()["citizen_name"] == "Ana Demo"
    assert esc_1.json()["review_status"] == "pending"

    # Second call is idempotent (same ticket)
    esc_2 = client.post("/api/history/2/escalate", json={})
    assert esc_2.status_code == 200
    assert esc_2.json()["ticket_code"] == ticket

    # 4. Stats & filtered history listing
    stats = client.get("/api/history/stats").json()
    assert stats["total_queries"] == 2
    assert stats["grounded_count"] == 1
    assert stats["abstained_count"] == 1
    assert stats["pending_escalations"] == 1

    pending_rows = client.get("/api/history?review_status=pending").json()
    assert len(pending_rows) == 1
    assert pending_rows[0]["ticket_code"] == ticket

    # 5. Full audit detail exposes chunk snapshot & escalation draft
    detail = client.get("/api/history/2").json()
    assert detail["id"] == 2
    assert detail["escalation_draft"] is not None
    assert isinstance(detail["retrieved_chunks"], list)

    # 6. Civil servant reviews and resolves ticket with staff notes
    reviewed = client.patch(
        "/api/history/2/review",
        json={
            "review_status": "resolved",
            "staff_notes": "Respondido por correo con enlace a ayudas autonómicas.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "resolved"
    assert reviewed.json()["staff_notes"] == "Respondido por correo con enlace a ayudas autonómicas."
    assert reviewed.json()["reviewed_at"] is not None

    stats_after = client.get("/api/history/stats").json()
    assert stats_after["pending_escalations"] == 0
    assert stats_after["resolved_escalations"] == 1


def test_history_endpoints_return_404_for_missing_query_id() -> None:
    client = _build_history_client()
    assert client.get("/api/history/999").status_code == 404
    assert client.post("/api/history/999/escalate", json={}).status_code == 404
    assert (
        client.patch("/api/history/999/review", json={"review_status": "resolved"}).status_code
        == 404
    )


def test_kiosk_only_mode_disables_admin_docs_and_management_apis() -> None:
    client = _build_history_client(kiosk_only=True)

    # Citizen Kiosk & health remain accessible
    assert client.get("/").status_code == 200
    health = client.get("/api/health").json()
    assert health["kiosk_only"] is True

    # Admin UI, OpenAPI docs, ingestion, corpus listing, and history audit APIs are locked down
    assert client.get("/admin").status_code == 404
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/documents").status_code == 404
    assert client.get("/api/history").status_code == 404
    assert client.get("/api/history/stats").status_code == 404

    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf").read_bytes()
    ingest_blocked = client.post(
        "/api/ingest",
        files={"file": ("vados.pdf", pdf_2026, "application/pdf")},
        data={"title": "Test", "doc_family": "test", "year": "2026"},
    )
    assert ingest_blocked.status_code == 404

    # Citizen query + escalation ticket submission still work cleanly
    q_resp = client.post(
        "/api/query",
        json={"question": "¿Hay subvención para aerotermia?", "only_active": False},
    )
    assert q_resp.status_code == 200
    qid = q_resp.json()["query_id"]
    assert qid == 1

    esc_resp = client.post(f"/api/history/{qid}/escalate", json={"citizen_name": "Demo"})
    assert esc_resp.status_code == 200
    assert esc_resp.json()["ticket_code"].startswith("ESC-")

    # Staff review endpoint remains blocked in kiosk-only mode
    assert client.patch(f"/api/history/{qid}/review", json={"review_status": "resolved"}).status_code == 404
