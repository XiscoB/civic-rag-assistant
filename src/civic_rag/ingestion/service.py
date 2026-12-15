"""Idempotent, version-aware municipal PDF ingestion service."""

from __future__ import annotations

from pathlib import Path

from civic_rag.db.repository import DocumentRepository
from civic_rag.embeddings.base import EmbeddingProvider
from civic_rag.ingestion.chunker import chunk_municipal_pages
from civic_rag.ingestion.pdf_extractor import (
    EmptyDocumentError,
    extract_pdf_pages,
    extract_pdf_pages_from_bytes,
)
from civic_rag.models import DocumentMetadata, IngestionOutcome, PageText


class IngestionService:
    """Orchestrates PDF extraction, SHA-256 idempotency, chunking, embedding, and persistence."""

    def __init__(
        self,
        *,
        repository: DocumentRepository,
        embedding_provider: EmbeddingProvider,
        max_chars: int = 1400,
        overlap_chars: int = 180,
    ) -> None:
        self._repository = repository
        self._embedding_provider = embedding_provider
        self._max_chars = max_chars
        self._overlap_chars = overlap_chars

    def ingest_pdf_path(
        self,
        pdf_path: Path | str,
        *,
        title: str,
        doc_family: str,
        year: int,
    ) -> IngestionOutcome:
        """Ingest a PDF file from disk with idempotency and validity versioning."""
        path = Path(pdf_path)
        pages, content_hash = extract_pdf_pages(path)
        metadata = DocumentMetadata(
            title=title,
            doc_family=doc_family,
            year=year,
            source_filename=path.name,
        )
        return self._ingest_extracted(metadata=metadata, pages=pages, content_hash=content_hash)

    def ingest_pdf_bytes(
        self,
        raw_bytes: bytes,
        *,
        metadata: DocumentMetadata,
    ) -> IngestionOutcome:
        """Ingest an in-memory PDF payload (e.g., from FastAPI file upload)."""
        pages, content_hash = extract_pdf_pages_from_bytes(
            raw_bytes,
            source_label=metadata.source_filename,
        )
        return self._ingest_extracted(metadata=metadata, pages=pages, content_hash=content_hash)

    def _ingest_extracted(
        self,
        *,
        metadata: DocumentMetadata,
        pages: list[PageText],
        content_hash: str,
    ) -> IngestionOutcome:
        existing = self._repository.get_by_content_hash(content_hash)
        if existing is not None:
            return IngestionOutcome(
                document_id=existing.id,
                status="skipped_duplicate",
                title=existing.title,
                doc_family=existing.doc_family,
                year=existing.year,
                vigente=existing.vigente,
                superseded_document_ids=[],
                page_count=existing.page_count,
                chunk_count=existing.chunk_count,
                content_hash=existing.content_hash,
            )

        chunks = chunk_municipal_pages(
            pages,
            max_chars=self._max_chars,
            overlap_chars=self._overlap_chars,
        )
        if not chunks:
            raise EmptyDocumentError(
                f"Chunking produced zero non-empty chunks for '{metadata.source_filename}'."
            )

        # Embed section + content together so semantic vectors capture article headings as well
        texts_to_embed = [f"{metadata.title}\n{chunk.section}\n{chunk.content}" for chunk in chunks]
        embeddings = self._embedding_provider.embed_texts(texts_to_embed)

        record, superseded_ids = self._repository.save_document_with_chunks(
            metadata=metadata,
            content_hash=content_hash,
            page_count=len(pages),
            chunks=chunks,
            embeddings=embeddings,
        )
        return IngestionOutcome(
            document_id=record.id,
            status="ingested",
            title=record.title,
            doc_family=record.doc_family,
            year=record.year,
            vigente=record.vigente,
            superseded_document_ids=superseded_ids,
            page_count=record.page_count,
            chunk_count=record.chunk_count,
            content_hash=record.content_hash,
        )
