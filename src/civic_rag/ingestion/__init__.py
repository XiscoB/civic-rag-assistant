"""PDF extraction, article-aware chunking, and idempotent ingestion service."""

from civic_rag.ingestion.chunker import chunk_municipal_pages
from civic_rag.ingestion.pdf_extractor import (
    EmptyDocumentError,
    compute_sha256,
    extract_pdf_pages,
    extract_pdf_pages_from_bytes,
)
from civic_rag.ingestion.service import IngestionService

__all__ = [
    "EmptyDocumentError",
    "IngestionService",
    "chunk_municipal_pages",
    "compute_sha256",
    "extract_pdf_pages",
    "extract_pdf_pages_from_bytes",
]
