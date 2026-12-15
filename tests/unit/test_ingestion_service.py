"""Unit tests for IngestionService idempotency and order-independent validity versioning."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.ingestion import IngestionService
from civic_rag.models import ChunkDraft, DocumentMetadata, DocumentRecord, SearchHit


class InMemoryDocumentRepository:
    """In-memory DocumentRepository test double mirroring PostgreSQL versioning rules."""

    def __init__(self) -> None:
        self.documents: dict[int, DocumentRecord] = {}
        self.chunks: dict[int, list[tuple[ChunkDraft, list[float]]]] = {}
        self._next_id = 1

    def check_health(self) -> bool:
        return True

    def get_by_content_hash(self, content_hash: str) -> DocumentRecord | None:
        for doc in self.documents.values():
            if doc.content_hash == content_hash:
                return doc
        return None

    def save_document_with_chunks(
        self,
        metadata: DocumentMetadata,
        content_hash: str,
        page_count: int,
        chunks: Sequence[ChunkDraft],
        embeddings: Sequence[list[float]],
    ) -> tuple[DocumentRecord, list[int]]:
        family_docs = [d for d in self.documents.values() if d.doc_family == metadata.doc_family]
        max_year = max((d.year for d in family_docs), default=None)

        superseded_ids: list[int] = []
        if max_year is not None and max_year > metadata.year:
            new_vigente = False
        else:
            new_vigente = True
            for existing in family_docs:
                if existing.vigente:
                    self.documents[existing.id] = existing.model_copy(update={"vigente": False})
                    superseded_ids.append(existing.id)

        doc_id = self._next_id
        self._next_id += 1
        record = DocumentRecord(
            id=doc_id,
            title=metadata.title,
            doc_family=metadata.doc_family,
            year=metadata.year,
            vigente=new_vigente,
            source_filename=metadata.source_filename,
            content_hash=content_hash,
            page_count=page_count,
            chunk_count=len(chunks),
            created_at=datetime.now(UTC),
        )
        self.documents[doc_id] = record
        self.chunks[doc_id] = list(zip(chunks, embeddings, strict=True))
        return record, superseded_ids

    def list_documents(self, *, only_active: bool = False) -> list[DocumentRecord]:
        docs = list(self.documents.values())
        if only_active:
            docs = [d for d in docs if d.vigente]
        return docs

    def search_vector(
        self,
        query_embedding: list[float],
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        return []

    def search_bm25(
        self,
        query_text: str,
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        return []


def test_ingestion_idempotency_and_in_order_versioning() -> None:
    repo = InMemoryDocumentRepository()
    embedder = DeterministicHashEmbeddingProvider(dimensions=32)
    service = IngestionService(repository=repo, embedding_provider=embedder)

    pdf_2025 = Path("sample_docs/ordenanza_fiscal_vados_2025.pdf")
    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf")

    out_2025 = service.ingest_pdf_path(
        pdf_2025,
        title="Ordenanza Vados 2025",
        doc_family="ordenanza_fiscal_vados",
        year=2025,
    )
    assert out_2025.status == "ingested"
    assert out_2025.vigente is True
    assert out_2025.superseded_document_ids == []

    # Re-ingesting identical PDF is a no-op
    dup_2025 = service.ingest_pdf_path(
        pdf_2025,
        title="Ordenanza Vados 2025",
        doc_family="ordenanza_fiscal_vados",
        year=2025,
    )
    assert dup_2025.status == "skipped_duplicate"
    assert dup_2025.document_id == out_2025.document_id
    assert len(repo.documents) == 1

    # Ingesting 2026 automatically supersedes 2025
    out_2026 = service.ingest_pdf_path(
        pdf_2026,
        title="Ordenanza Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
    )
    assert out_2026.status == "ingested"
    assert out_2026.vigente is True
    assert out_2026.superseded_document_ids == [out_2025.document_id]
    assert repo.documents[out_2025.document_id].vigente is False
    assert repo.documents[out_2026.document_id].vigente is True


def test_reverse_order_versioning_keeps_newer_year_active() -> None:
    repo = InMemoryDocumentRepository()
    embedder = DeterministicHashEmbeddingProvider(dimensions=32)
    service = IngestionService(repository=repo, embedding_provider=embedder)

    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf")
    pdf_2025 = Path("sample_docs/ordenanza_fiscal_vados_2025.pdf")

    out_2026 = service.ingest_pdf_path(
        pdf_2026,
        title="Ordenanza Vados 2026",
        doc_family="ordenanza_fiscal_vados",
        year=2026,
    )
    out_2025 = service.ingest_pdf_path(
        pdf_2025,
        title="Ordenanza Vados 2025",
        doc_family="ordenanza_fiscal_vados",
        year=2025,
    )

    assert out_2026.vigente is True
    assert out_2025.vigente is False
    assert out_2025.superseded_document_ids == []
    assert repo.documents[out_2026.document_id].vigente is True
    assert repo.documents[out_2025.document_id].vigente is False
