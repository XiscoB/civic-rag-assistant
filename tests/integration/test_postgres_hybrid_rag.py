"""Integration tests against a real PostgreSQL 16 + pgvector database.

Run with:
    uv run pytest -m integration
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import pytest

from civic_rag.config import get_settings
from civic_rag.db import (
    PostgresDocumentRepository,
    PostgresQueryHistoryRepository,
    ensure_schema,
)
from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.ingestion import IngestionService
from civic_rag.models import EscalationDraft, QueryResponse
from civic_rag.retrieval import HybridRetriever


def _database_reachable(url: str) -> bool:
    try:
        with psycopg.connect(url, connect_timeout=2):
            return True
    except psycopg.Error:
        return False


@pytest.mark.integration
def test_postgres_ingestion_idempotency_validity_and_hybrid_search() -> None:
    settings = get_settings()
    database_url = os.getenv("TEST_DATABASE_URL", settings.database_url)
    if not _database_reachable(database_url):
        pytest.skip(f"PostgreSQL is not reachable at {database_url}")

    # Use an isolated temporary schema inside Postgres so we never clobber the user's main corpus
    test_schema = "civic_rag_it_test"
    with psycopg.connect(database_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(f"DROP SCHEMA IF EXISTS {test_schema} CASCADE;")
        cur.execute(f"CREATE SCHEMA {test_schema};")

    sep = "&" if "?" in database_url else "?"
    scoped_url = f"{database_url}{sep}options=-csearch_path%3D{test_schema},public"

    try:
        ensure_schema(scoped_url, embedding_dimensions=64)
        repo = PostgresDocumentRepository(scoped_url)
        assert repo.check_health() is True

        embedder = DeterministicHashEmbeddingProvider(dimensions=64)
        service = IngestionService(repository=repo, embedding_provider=embedder)

        manifest = json.loads(Path("sample_docs/manifest.json").read_text(encoding="utf-8"))
        outcomes = [
            service.ingest_pdf_path(
                Path("sample_docs") / entry["filename"],
                title=entry["title"],
                doc_family=entry["doc_family"],
                year=int(entry["year"]),
            )
            for entry in manifest
        ]
        assert all(o.status == "ingested" for o in outcomes)

        docs = repo.list_documents(only_active=False)
        assert len(docs) == 5
        active_docs = [d for d in docs if d.vigente]
        inactive_docs = [d for d in docs if not d.vigente]
        assert len(active_docs) == 4
        assert len(inactive_docs) == 1
        assert inactive_docs[0].year == 2025
        assert inactive_docs[0].doc_family == "ordenanza_fiscal_vados"

        # Re-ingest all 5 -> strict idempotency
        second_pass = [
            service.ingest_pdf_path(
                Path("sample_docs") / entry["filename"],
                title=entry["title"],
                doc_family=entry["doc_family"],
                year=int(entry["year"]),
            )
            for entry in manifest
        ]
        assert all(o.status == "skipped_duplicate" for o in second_pass)
        assert len(repo.list_documents(only_active=False)) == 5

        retriever = HybridRetriever(
            repository=repo,
            embedding_provider=embedder,
            top_k_vector=10,
            top_k_bm25=10,
            top_k_final=5,
        )

        # Active-only hybrid search must NEVER return the 2025 repealed ordinance
        vado_results = retriever.retrieve("¿cuánto cuesta el vado por metro lineal en zona A?")
        assert len(vado_results) > 0
        assert all(r.vigente is True for r in vado_results)
        assert all(r.year != 2025 for r in vado_results)
        assert any("45,00" in r.content for r in vado_results)

        # Accent-insensitive Spanish lexical query works cleanly
        obra_bm25 = retriever.retrieve(
            "declaracion responsable obra menor presupuesto",
            mode="bm25",
            top_k=5,
        )
        assert len(obra_bm25) > 0
        assert all(r.bm25_score is not None and r.vector_score is None for r in obra_bm25)
        assert any("30.000" in r.content for r in obra_bm25)

        # Historical query explicitly includes superseded 2025 ordinance
        hist_results = retriever.retrieve(
            "tarifa 38,00 euros vado 2025",
            only_active=False,
            top_k=5,
        )
        assert any(r.year == 2025 and r.vigente is False for r in hist_results)

        # Verify persistent PostgreSQL query_logs, escalation ticket, and staff review
        history_repo = PostgresQueryHistoryRepository(scoped_url)
        logged_id = history_repo.log_query(
            QueryResponse(
                question="¿Hay subvención para aerotermia?",
                answer="No consta en la normativa vigente.",
                citations=[],
                retrieved_chunks=vado_results[:2],
                grounded=False,
                abstained=True,
                confidence=0.1,
                abstention_reason="Sin evidencia",
                escalation_draft=EscalationDraft(
                    suggested_department="Área de Hacienda, Tributos y Subvenciones",
                    citizen_question="¿Hay subvención para aerotermia?",
                    reason="Sin evidencia",
                    checked_sources=[],
                    draft_message="Derivación de prueba",
                    priority="high",
                ),
                retrieval_mode="hybrid",
                reranked=False,
                latency_ms=150.0,
            ),
            channel="citizen_kiosk",
            only_active=True,
        )
        escalated = history_repo.submit_escalation(
            logged_id,
            citizen_name="Ciudadano Test",
            citizen_contact="test@ejemplo.es",
        )
        assert escalated is not None
        assert escalated.ticket_code is not None
        assert escalated.ticket_code.startswith("ESC-")
        assert len(escalated.retrieved_chunks) == 2

        resolved = history_repo.update_review(
            logged_id,
            review_status="resolved",
            staff_notes="Caso atendido en prueba de integración.",
        )
        assert resolved is not None
        assert resolved.review_status == "resolved"
        assert resolved.reviewed_at is not None

        stats = history_repo.get_stats()
        assert stats.total_queries == 1
        assert stats.resolved_escalations == 1
    finally:
        with psycopg.connect(database_url, autocommit=True) as conn, conn.cursor() as cur:
            cur.execute(f"DROP SCHEMA IF EXISTS {test_schema} CASCADE;")
