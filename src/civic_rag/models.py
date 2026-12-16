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
    rerank_score: float | None = None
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


class Citation(BaseModel):
    """Verifiable source citation resolved strictly from a retrieved chunk."""

    chunk_id: int
    document_id: int
    title: str
    doc_family: str
    year: int
    section: str
    page: int
    label: str


class EscalationDraft(BaseModel):
    """Structured human-in-the-loop escalation payload for municipal staff."""

    suggested_department: str
    citizen_question: str
    reason: str
    checked_sources: list[str] = Field(default_factory=list)
    draft_message: str
    priority: Literal["normal", "high"] = "normal"


class QueryRequest(BaseModel):
    """HTTP payload for grounded municipal RAG queries."""

    question: str = Field(..., min_length=2, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    mode: RetrievalMode = "hybrid"
    only_active: bool = True
    rerank: bool | None = None


class QueryResponse(BaseModel):
    """Structured, grounded RAG response with full retrieval transparency."""

    question: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    retrieved_chunks: list[RetrievalResult] = Field(default_factory=list)
    grounded: bool
    abstained: bool
    confidence: float = Field(..., ge=0.0, le=1.0)
    abstention_reason: str | None = None
    escalation_draft: EscalationDraft | None = None
    retrieval_mode: RetrievalMode = "hybrid"
    reranked: bool = False
    latency_ms: float = 0.0


class TranscriptionResult(BaseModel):
    """Structured local speech-to-text output returned by an ASR provider."""

    text: str
    language: str = "es"
    duration_seconds: float = Field(default=0.0, ge=0.0)
    device_used: str = "cpu"
    hotwords_applied: list[str] = Field(default_factory=list)


class VoiceQueryResponse(BaseModel):
    """Combined voice transcription + grounded RAG response for POST /api/query/voice."""

    transcription: TranscriptionResult
    rag: QueryResponse


class ProviderHealth(BaseModel):
    """Operational status for an external or local dependency."""

    provider: str
    model: str
    ok: bool
    detail: str = ""


class HealthResponse(BaseModel):
    """Service health overview returned by GET /api/health."""

    status: Literal["ok", "degraded"]
    database_ok: bool
    pgvector_ok: bool
    embeddings: ProviderHealth
    llm: ProviderHealth
    asr: ProviderHealth | None = None
    documents_total: int = 0
    documents_active: int = 0
