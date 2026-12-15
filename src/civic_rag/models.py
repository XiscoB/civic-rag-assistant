"""Core domain models for documents, chunks, ingestion outcomes, and retrieval results."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RetrievalMode = Literal["hybrid", "vector", "bm25"]


class DocumentMetadata(BaseModel):
    """Input metadata describing a municipal document to ingest."""

    title: str = Field(..., min_length=1)
    doc_family: str = Field(..., min_length=1)
    year: int = Field(..., ge=1900, le=2100)
    source_filename: str = Field(..., min_length=1)


class DocumentRecord(BaseModel):
    """Persisted municipal document revision with regulatory validity status."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    doc_family: str
    year: int
    vigente: bool
    source_filename: str
    content_hash: str
    page_count: int
    chunk_count: int = 0
    created_at: datetime


class PageText(BaseModel):
    """Extracted text from a single 1-based PDF page."""

    page: int = Field(..., ge=1)
    text: str


class ChunkDraft(BaseModel):
    """Article/section-aware chunk prior to embedding and persistence."""

    chunk_index: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    section: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)


class SearchHit(BaseModel):
    """Single-leg retrieval candidate returned by vector or lexical search."""

    chunk_id: int
    document_id: int
    title: str
    doc_family: str
    year: int
    vigente: bool
    page: int
    section: str
    chunk_index: int
    content: str
    score: float
    rank: int = Field(..., ge=1)


class RetrievalResult(BaseModel):
    """Ranked retrieval candidate with full provenance and per-stage score breakdown."""

    chunk_id: int
    document_id: int
    title: str
    doc_family: str
    year: int
    vigente: bool
    page: int
    section: str
    chunk_index: int
    content: str
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float
    retrieval_mode: RetrievalMode = "hybrid"


class IngestionOutcome(BaseModel):
    """Structured result returned after attempting to ingest a PDF document."""

    document_id: int
    status: Literal["ingested", "skipped_duplicate"]
    title: str
    doc_family: str
    year: int
    vigente: bool
    superseded_document_ids: list[int] = Field(default_factory=list)
    page_count: int
    chunk_count: int
    content_hash: str
