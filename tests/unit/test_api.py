"""FastAPI TestClient contract tests covering /api/health, /api/documents, /api/ingest, /api/query."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from civic_rag.api import AppContainer, create_app
from civic_rag.config import Settings
from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.generation import GroundedRAGService
from civic_rag.ingestion import IngestionService
from civic_rag.llm import DeterministicMockLLMProvider, LLMError
from civic_rag.models import ChunkDraft, DocumentMetadata, DocumentRecord, SearchHit
from civic_rag.retrieval import HybridRetriever


class FullInMemoryRepository:
    """In-memory repository supporting both ingestion and hybrid retrieval for FastAPI tests."""

    def __init__(self) -> None:
        self.documents: dict[int, DocumentRecord] = {}
        self.chunks: list[dict[str, object]] = []
        self._next_doc_id = 1
        self._next_chunk_id = 1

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
        superseded: list[int] = []

        if max_year is not None and max_year > metadata.year:
            vigente = False
        else:
            vigente = True
            for existing in family_docs:
                if existing.vigente:
                    self.documents[existing.id] = existing.model_copy(update={"vigente": False})
                    superseded.append(existing.id)

        doc_id = self._next_doc_id
        self._next_doc_id += 1
        record = DocumentRecord(
            id=doc_id,
            title=metadata.title,
            doc_family=metadata.doc_family,
            year=metadata.year,
            vigente=vigente,
            source_filename=metadata.source_filename,
            content_hash=content_hash,
            page_count=page_count,
            chunk_count=len(chunks),
            created_at=datetime.now(UTC),
        )
        self.documents[doc_id] = record
        for ch, emb in zip(chunks, embeddings, strict=True):
            self.chunks.append(
                {
                    "chunk_id": self._next_chunk_id,
                    "document_id": doc_id,
                    "chunk": ch,
                    "embedding": emb,
                }
            )
            self._next_chunk_id += 1
        return record, superseded

    def list_documents(self, *, only_active: bool = False) -> list[DocumentRecord]:
        docs = list(self.documents.values())
        return [d for d in docs if d.vigente] if only_active else docs

    def search_vector(
        self,
        query_embedding: list[float],
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        scored: list[tuple[float, dict[str, object], DocumentRecord]] = []
        for item in self.chunks:
            doc = self.documents[int(item["document_id"])]  # type: ignore[arg-type]
            if only_active and not doc.vigente:
                continue
            emb = item["embedding"]
            assert isinstance(emb, list)
            dot = sum(a * b for a, b in zip(query_embedding, emb, strict=True))
            scored.append((dot, item, doc))

        scored.sort(key=lambda x: (-x[0], int(x[1]["chunk_id"])))  # type: ignore[arg-type]
        return [
            self._to_hit(item, doc, score=score, rank=idx)
            for idx, (score, item, doc) in enumerate(scored[:top_k], start=1)
        ]

    def search_bm25(
        self,
        query_text: str,
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        q_words = {w.lower() for w in query_text.split() if len(w) >= 3}
        scored: list[tuple[float, dict[str, object], DocumentRecord]] = []
        for item in self.chunks:
            doc = self.documents[int(item["document_id"])]  # type: ignore[arg-type]
            if only_active and not doc.vigente:
                continue
            ch = item["chunk"]
            assert isinstance(ch, ChunkDraft)
            haystack = f"{ch.section} {ch.content}".lower()
            matches = sum(1 for w in q_words if w in haystack)
            if matches > 0:
                score = matches / max(1, math.sqrt(len(haystack)))
                scored.append((score, item, doc))

        scored.sort(key=lambda x: (-x[0], int(x[1]["chunk_id"])))  # type: ignore[arg-type]
        return [
            self._to_hit(item, doc, score=score, rank=idx)
            for idx, (score, item, doc) in enumerate(scored[:top_k], start=1)
        ]

    @staticmethod
    def _to_hit(
        item: dict[str, object],
        doc: DocumentRecord,
        *,
        score: float,
        rank: int,
    ) -> SearchHit:
        ch = item["chunk"]
        assert isinstance(ch, ChunkDraft)
        return SearchHit(
            chunk_id=int(item["chunk_id"]),  # type: ignore[arg-type]
            document_id=doc.id,
            title=doc.title,
            doc_family=doc.doc_family,
            year=doc.year,
            vigente=doc.vigente,
            page=ch.page,
            section=ch.section,
            chunk_index=ch.chunk_index,
            content=ch.content,
            score=float(score),
            rank=rank,
        )


def _build_test_client(llm_provider: object | None = None) -> TestClient:
    settings = Settings(
        embedding_provider="mock",
        embedding_dimensions=64,
        llm_provider="mock",
        min_evidence_vector_score=0.05,
    )
    repo = FullInMemoryRepository()
    embedder = DeterministicHashEmbeddingProvider(dimensions=64)
    llm = llm_provider or DeterministicMockLLMProvider()
    ingestion = IngestionService(repository=repo, embedding_provider=embedder)
    retriever = HybridRetriever(repository=repo, embedding_provider=embedder)
    rag = GroundedRAGService(
        retriever=retriever,
        llm_provider=llm,  # type: ignore[arg-type]
        min_evidence_vector_score=0.05,
    )
    container = AppContainer(
        settings=settings,
        repository=repo,
        embedding_provider=embedder,
        llm_provider=llm,  # type: ignore[arg-type]
        ingestion_service=ingestion,
        retriever=retriever,
        rag_service=rag,
    )
    return TestClient(create_app(container))


def test_health_ingest_documents_and_grounded_query_flow() -> None:
    client = _build_test_client()

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"
    assert health_resp.json()["database_ok"] is True

    pdf_2025 = Path("sample_docs/ordenanza_fiscal_vados_2025.pdf").read_bytes()
    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf").read_bytes()

    r1 = client.post(
        "/api/ingest",
        files={"file": ("ordenanza_fiscal_vados_2025.pdf", pdf_2025, "application/pdf")},
        data={"title": "Ordenanza Vados 2025", "doc_family": "ordenanza_fiscal_vados", "year": "2025"},
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "ingested"
    assert r1.json()["vigente"] is True

    # Duplicate upload -> skipped_duplicate
    r1_dup = client.post(
        "/api/ingest",
        files={"file": ("ordenanza_fiscal_vados_2025.pdf", pdf_2025, "application/pdf")},
        data={"title": "Ordenanza Vados 2025", "doc_family": "ordenanza_fiscal_vados", "year": "2025"},
    )
    assert r1_dup.status_code == 200
    assert r1_dup.json()["status"] == "skipped_duplicate"

    # Newer 2026 upload supersedes 2025
    r2 = client.post(
        "/api/ingest",
        files={"file": ("ordenanza_fiscal_vados_2026.pdf", pdf_2026, "application/pdf")},
        data={"title": "Ordenanza Vados 2026", "doc_family": "ordenanza_fiscal_vados", "year": "2026"},
    )
    assert r2.status_code == 200
    assert r2.json()["vigente"] is True
    assert r2.json()["superseded_document_ids"] == [1]

    all_docs = client.get("/api/documents").json()
    active_docs = client.get("/api/documents?only_active=true").json()
    assert len(all_docs) == 2
    assert len(active_docs) == 1
    assert active_docs[0]["year"] == 2026

    # Grounded query returns only active 2026 chunks + verified citations
    q_resp = client.post(
        "/api/query",
        json={"question": "¿Cuál es la tarifa anual del vado en Zona A?"},
    )
    assert q_resp.status_code == 200
    body = q_resp.json()
    assert body["grounded"] is True
    assert body["abstained"] is False
    assert len(body["citations"]) >= 1
    assert all(c["year"] == 2026 for c in body["citations"])
    assert all(ch["vigente"] is True for ch in body["retrieved_chunks"])


def test_api_rejects_invalid_uploads_and_handles_llm_503() -> None:
    client = _build_test_client()

    non_pdf = client.post(
        "/api/ingest",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"title": "Notas", "doc_family": "otros", "year": "2026"},
    )
    assert non_pdf.status_code == 400

    empty_pdf = client.post(
        "/api/ingest",
        files={"file": ("empty.pdf", b"", "application/pdf")},
        data={"title": "Vacío", "doc_family": "otros", "year": "2026"},
    )
    assert empty_pdf.status_code == 400

    class FailingLLM:
        provider_name = "ollama"
        model_name = "qwen2.5:7b-instruct"

        def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, object]:
            raise LLMError("Ollama connection refused")

        def check_health(self) -> bool:
            return False

    failing_client = _build_test_client(llm_provider=FailingLLM())
    assert failing_client.get("/api/health").json()["status"] == "degraded"

    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf").read_bytes()
    failing_client.post(
        "/api/ingest",
        files={"file": ("vados_2026.pdf", pdf_2026, "application/pdf")},
        data={"title": "Ordenanza Vados 2026", "doc_family": "ordenanza_fiscal_vados", "year": "2026"},
    )
    q_err = failing_client.post("/api/query", json={"question": "tarifa vado Zona A"})
    assert q_err.status_code == 503
