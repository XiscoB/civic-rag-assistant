"""Dependency container wiring repository, providers, ingestion, and grounded RAG services."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from civic_rag.asr import ASRProvider, DisabledASRProvider, create_asr_provider
from civic_rag.config import Settings, get_settings
from civic_rag.db import (
    DocumentRepository,
    InMemoryQueryHistoryRepository,
    PostgresDocumentRepository,
    PostgresQueryHistoryRepository,
    QueryHistoryRepository,
    ensure_schema,
)
from civic_rag.embeddings import EmbeddingProvider, create_embedding_provider
from civic_rag.generation import GroundedRAGService
from civic_rag.ingestion import IngestionService
from civic_rag.llm import LLMProvider, create_llm_provider
from civic_rag.retrieval import HybridRetriever


@dataclass
class AppContainer:
    """Explicit dependency container for production and test injection."""

    settings: Settings
    repository: DocumentRepository
    embedding_provider: EmbeddingProvider
    llm_provider: LLMProvider
    ingestion_service: IngestionService
    retriever: HybridRetriever
    rag_service: GroundedRAGService
    asr_provider: ASRProvider = None  # type: ignore[assignment]
    history_repository: QueryHistoryRepository = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.asr_provider is None:
            self.asr_provider = DisabledASRProvider()
        if self.history_repository is None:
            self.history_repository = InMemoryQueryHistoryRepository()

    def check_embedding_health(self) -> tuple[bool, str]:
        """Check whether the configured embedding provider is operational."""
        provider_kind = self.settings.embedding_provider
        model = self.embedding_provider.model_name

        if provider_kind == "mock":
            return True, "deterministic mock provider active"

        if provider_kind == "ollama":
            try:
                resp = httpx.get(
                    f"{self.settings.ollama_base_url.rstrip('/')}/api/tags",
                    timeout=5.0,
                )
                resp.raise_for_status()
                models = resp.json().get("models", [])
                names = {str(m.get("name", "")) for m in models if isinstance(m, dict)}
                ok = model in names or f"{model}:latest" in names
                return ok, "available" if ok else f"model '{model}' not found in Ollama"
            except (httpx.HTTPError, ValueError) as exc:
                return False, f"unreachable: {exc.__class__.__name__}"

        if provider_kind == "openai_compatible":
            if not self.settings.embedding_api_base_url or not self.settings.embedding_api_key:
                return False, "server-side credentials missing"
            try:
                resp = httpx.get(
                    f"{self.settings.embedding_api_base_url.rstrip('/')}/models",
                    headers={"Authorization": f"Bearer {self.settings.embedding_api_key}"},
                    timeout=5.0,
                )
                return resp.status_code < 500, f"HTTP {resp.status_code}"
            except httpx.HTTPError as exc:
                return False, f"unreachable: {exc.__class__.__name__}"

        return False, "unknown provider"


def build_default_container(
    settings: Settings | None = None,
    *,
    init_schema: bool = False,
) -> AppContainer:
    """Instantiate the production container from server-side environment settings."""
    cfg = settings or get_settings()
    if init_schema:
        ensure_schema(cfg.database_url, embedding_dimensions=cfg.embedding_dimensions)

    repository = PostgresDocumentRepository(cfg.database_url)
    embedding_provider = create_embedding_provider(cfg)
    llm_provider = create_llm_provider(cfg)
    ingestion_service = IngestionService(
        repository=repository,
        embedding_provider=embedding_provider,
        max_chars=cfg.chunk_max_chars,
        overlap_chars=cfg.chunk_overlap_chars,
    )
    retriever = HybridRetriever(
        repository=repository,
        embedding_provider=embedding_provider,
        top_k_vector=cfg.retrieval_top_k_vector,
        top_k_bm25=cfg.retrieval_top_k_bm25,
        top_k_final=cfg.retrieval_top_k_final,
        rrf_k=cfg.rrf_k,
    )
    rag_service = GroundedRAGService(
        retriever=retriever,
        llm_provider=llm_provider,
        min_evidence_rrf_score=cfg.min_evidence_rrf_score,
        min_evidence_vector_score=cfg.min_evidence_vector_score,
        low_confidence_threshold=cfg.low_confidence_threshold,
        default_reranker_mode=cfg.reranker_mode,
    )
    asr_provider = create_asr_provider(cfg)
    history_repository = PostgresQueryHistoryRepository(cfg.database_url)
    return AppContainer(
        settings=cfg,
        repository=repository,
        embedding_provider=embedding_provider,
        llm_provider=llm_provider,
        ingestion_service=ingestion_service,
        retriever=retriever,
        rag_service=rag_service,
        asr_provider=asr_provider,
        history_repository=history_repository,
    )
