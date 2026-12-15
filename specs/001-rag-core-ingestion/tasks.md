# Tasks: Core Municipal Document Ingestion & Hybrid Retrieval

**Input**: Design documents from `/specs/001-rag-core-ingestion/`
**Prerequisites**: `plan.md`, `spec.md`, `data-model.md`

## Phase 1: Setup & Infrastructure

- [x] T001 Create `docker-compose.yml` for PostgreSQL 16 + `pgvector` (`pgvector/pgvector:pg16`) with healthcheck and persistent volume
- [x] T002 Create `src/civic_rag/` package skeleton, `src/civic_rag/config.py` (Pydantic Settings), and `src/civic_rag/models.py` (domain models)
- [x] T003 Sync Python 3.12 virtual environment with `uv sync` and verify `pytest` and `ruff` run cleanly

## Phase 2: Foundational Database & Embedding Providers (US4)

- [x] T004 Implement PostgreSQL DDL and `ensure_schema()` in `src/civic_rag/db/schema.py` (`vector`, `unaccent`, `civic_unaccent`, `documents`, `document_chunks`, unique active-family partial index, HNSW + GIN indexes)
- [x] T005 [P] Implement embedding provider protocol and dimension validator in `src/civic_rag/embeddings/base.py`
- [x] T006 [P] Implement `OllamaEmbeddingProvider` (`src/civic_rag/embeddings/ollama.py`), `OpenAICompatEmbeddingProvider` (`src/civic_rag/embeddings/openai_compat.py`), `DeterministicHashEmbeddingProvider` (`src/civic_rag/embeddings/mock.py`), and `create_embedding_provider` (`src/civic_rag/embeddings/factory.py`)
- [x] T007 Implement `DocumentRepository` protocol and `PostgresDocumentRepository` in `src/civic_rag/db/repository.py` (idempotent lookup by SHA-256, transactional order-independent `vigente` versioning, bulk chunk insert, vector search, Spanish lexical search, document listing)

## Phase 3: Synthetic Corpus & Article-Aware Ingestion (US1 & US2)

- [x] T008 [P] Implement PDF page-by-page extraction and SHA-256 content hashing in `src/civic_rag/ingestion/pdf_extractor.py`
- [x] T009 [P] Implement Spanish municipal article/section-aware chunker with controlled overlap in `src/civic_rag/ingestion/chunker.py`
- [x] T010 Implement `IngestionService` in `src/civic_rag/ingestion/service.py` coordinating extraction, idempotency check, chunking, batch embedding, and transactional persistence/versioning
- [x] T011 Implement reproducible synthetic Spanish municipal corpus generator in `scripts/generate_sample_pdfs.py` and generate all 5 PDFs + `sample_docs/manifest.json`

## Phase 4: Hybrid Retrieval & CLI (US3)

- [x] T012 [P] Implement pure-Python Reciprocal Rank Fusion (`fuse_rrf`) with full score/rank breakdown in `src/civic_rag/retrieval/rrf.py`
- [x] T013 Implement `HybridRetriever` in `src/civic_rag/retrieval/hybrid.py` supporting `hybrid`, `vector`, and `bm25` modes with `only_active=True` default and optional historical mode
- [x] T014 Implement CLI entrypoints in `src/civic_rag/cli.py` (`init-db`, `ingest`, `search`) and bulk sample ingestion script `scripts/ingest_samples.py`

## Phase 5: Automated Testing & End-to-End Verification

- [x] T015 [P] Write offline unit tests in `tests/unit/test_chunker.py`, `tests/unit/test_embeddings.py`, `tests/unit/test_rrf.py`, `tests/unit/test_ingestion_service.py`, and `tests/unit/test_hybrid_retriever.py`
- [x] T016 Write PostgreSQL + `pgvector` integration tests in `tests/integration/test_postgres_hybrid_rag.py`
- [x] T017 Start Docker Postgres, run `uv run ruff check .`, run offline `uv run pytest -m "not integration"`, run `scripts/ingest_samples.py` twice (verifying idempotency & validity) against real Postgres + Ollama `bge-m3`, and run integration tests
