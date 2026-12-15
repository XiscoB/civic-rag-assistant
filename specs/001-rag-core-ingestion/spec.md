# Feature Specification: Core Municipal Document Ingestion & Hybrid Retrieval

**Feature Branch**: `001-rag-core-ingestion`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Spec 001: Core storage schema for versioned municipal documents and chunks, reproducible synthetic Spanish municipal PDF corpus generator, article/section-aware PDF ingestion pipeline (CLI + service) with SHA-256 idempotency and automatic regulatory validity versioning per document family, decoupled embedding provider abstraction (local default, OpenAI-compatible remote, and deterministic test double), and hybrid semantic + Spanish lexical search with Reciprocal Rank Fusion (RRF), active-only validity filtering by default, optional historical lookup, and transparent per-chunk score breakdown."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Synthetic Municipal Corpus Generation & Structured Ingestion (Priority: P1)

As a municipal system maintainer, I want to generate a realistic, 100% synthetic set of Spanish municipal regulatory PDFs and ingest them via CLI or programmatic service so that each ordinance and procedure sheet is stored with clean page-level and article/section-level provenance.

**Why this priority**: Without a reproducible synthetic corpus and clean article-aware ingestion, no downstream retrieval, grounded answering, or evaluation can operate reliably.

**Independent Test**: Can be fully tested by generating the 5 synthetic municipal PDFs, running the ingestion command against a clean store, and verifying that all 5 documents and their article-scoped chunks are persisted with accurate page numbers, section headings, and metadata.

**Acceptance Scenarios**:

1. **Given** an empty document store and the synthetic corpus generator, **When** the maintainer generates the 5 sample municipal PDFs, **Then** 5 multi-page Spanish regulatory documents (2025 and 2026 curb-cut fee ordinances, 2026 noise and minor works ordinance, 2026 municipal procedures catalog, and 2026 summer terrace decree) are created with numbered articles, fee tables, schedules, and zero references to real municipalities or private individuals.
2. **Given** a multi-page regulatory PDF containing numbered articles (e.g., `Artículo 1`, `Artículo 2`, `Disposición Adicional`) and tables, **When** the ingestion pipeline processes the file, **Then** text is extracted page by page and segmented along article/section boundaries so articles are not arbitrarily split mid-clause unless they exceed the maximum chunk size, in which case controlled overlap preserves continuity.
3. **Given** an ingested chunk, **When** its metadata is inspected, **Then** it carries traceable provenance including document title, document family, year, active validity status, page number, detected article/section label, chunk index, and content hash.

---

### User Story 2 - Idempotent Re-Ingestion & Regulatory Validity Versioning (Priority: P1)

As a municipal system maintainer, I want re-ingesting an unchanged ordinance to be a safe no-op and ingesting a newer annual revision to automatically supersede older versions so that citizens never receive outdated fees or repealed rules.

**Why this priority**: Preventing duplicate chunks and preventing repealed ordinances (such as 2025 fees) from contaminating answers is a core constitutional guarantee of the project.

**Independent Test**: Can be fully tested by ingesting the 2025 curb-cut ordinance, re-ingesting the exact same file (verifying zero duplicate documents or chunks), and then ingesting the 2026 curb-cut ordinance in the same document family (verifying 2025 becomes inactive and 2026 becomes active—and confirming the same final state even if ingested in reverse order).

**Acceptance Scenarios**:

1. **Given** a PDF that has already been ingested, **When** the same PDF (identical content fingerprint) is ingested again, **Then** the pipeline detects the duplicate, skips re-embedding and re-insertion, reports a skipped/unchanged status, and leaves document and chunk counts unchanged.
2. **Given** `ordenanza_fiscal_vados_2025.pdf` (`doc_family = ordenanza_fiscal_vados`, `year = 2025`) is currently active (`vigente = true`), **When** `ordenanza_fiscal_vados_2026.pdf` (`doc_family = ordenanza_fiscal_vados`, `year = 2026`) is ingested, **Then** the 2026 revision is stored as `vigente = true` and the 2025 revision is atomically updated to `vigente = false`.
3. **Given** `ordenanza_fiscal_vados_2026.pdf` is already active (`vigente = true`), **When** the older `ordenanza_fiscal_vados_2025.pdf` is ingested afterward, **Then** the 2025 revision is stored as `vigente = false` and the 2026 revision remains `vigente = true`.
4. **Given** two revisions of the same `doc_family` with the same `year` but different content fingerprints (a mid-year amendment), **When** the newer file is ingested, **Then** the newly ingested revision becomes `vigente = true` and the earlier same-year revision becomes `vigente = false`.

---

### User Story 3 - Hybrid Search with Validity Filtering & Score Breakdown (Priority: P1)

As a municipal RAG pipeline or technical inspector, I want to query the indexed corpus using combined semantic and Spanish lexical search fused with Reciprocal Rank Fusion (RRF), filtered to active regulations by default, so that both exact administrative terms (e.g., "vado", "IBI", "artículo 4") and paraphrased citizen questions retrieve the right passages with transparent scoring.

**Why this priority**: High-recall, validity-safe retrieval with observable per-stage scores is the foundation of grounded answering and comparative RAG evaluation.

**Independent Test**: Can be fully tested by indexing the 5 synthetic documents and executing queries across `hybrid`, `vector`, and `bm25` retrieval modes, confirming that repealed 2025 content is excluded by default, included when historical lookup is explicitly requested, and that every result includes a complete score and rank breakdown.

**Acceptance Scenarios**:

1. **Given** both the 2025 (inactive) and 2026 (active) curb-cut fee ordinances are indexed, **When** a user queries "¿cuánto cuesta el vado por metro lineal?", **Then** only chunks from active (`vigente = true`) documents are considered during retrieval and ranking, and no chunk from the 2025 ordinance appears in the results.
2. **Given** the same indexed corpus, **When** a caller explicitly requests historical search (`only_active = false`), **Then** chunks from both active (2026) and superseded (2025) documents may appear in the results with their `vigente` flag clearly reported.
3. **Given** a query containing exact municipal terminology or paraphrased citizen phrasing, **When** hybrid retrieval executes, **Then** semantic candidates and Spanish lexical candidates are each ranked over the filtered corpus and fused via Reciprocal Rank Fusion (`1 / (k + rank)`), returning the top-K chunks ordered by descending `rrf_score`.
4. **Given** any returned retrieval result, **When** inspected by downstream API or evaluation tools, **Then** each item exposes its chunk identifier, text, provenance metadata, `vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, and `rrf_score`.
5. **Given** a caller evaluating retrieval strategies, **When** the caller selects retrieval mode `vector`, `bm25`, or `hybrid`, **Then** the retriever executes only the requested retrieval path(s) while returning the same consistent result structure.

---

### User Story 4 - Pluggable Local-First Embedding Provider (Priority: P2)

As a developer or CI runner, I want embedding generation to sit behind a clean provider contract with a zero-cost local default, an optional server-side remote endpoint, and a deterministic test double so that I can run local ingestion offline, optionally switch to a remote endpoint via environment configuration, and run unit tests without external services.

**Why this priority**: Enables zero-cost local reproducibility and deterministic CI testing without locking the ingestion and retrieval core to a single model host.

**Independent Test**: Can be fully tested by instantiating each embedding provider configuration (deterministic mock, local Ollama adapter, and OpenAI-compatible adapter), verifying dimension consistency, batching behavior, and clean error reporting when a configured provider is unreachable.

**Acceptance Scenarios**:

1. **Given** default local configuration, **When** the embedding provider embeds text passages or queries, **Then** it connects to the local embedding service and produces vectors matching the configured embedding dimension.
2. **Given** server-side environment configuration selecting an OpenAI-compatible remote embedding provider, **When** embeddings are requested, **Then** the adapter calls the configured endpoint using server-side credentials with bounded retries on transient failures and never requires UI-supplied keys.
3. **Given** unit tests running in CI without Ollama or network access, **When** the deterministic test embedding provider is injected, **Then** identical inputs always produce identical normalized vectors of the expected dimension.

---

### Edge Cases

- **Empty or scanned PDF without extractable text**: Ingestion MUST fail cleanly with a clear validation error rather than storing zero-chunk empty documents or silently succeeding.
- **Oversized single article**: If a single legal article exceeds the configured maximum chunk size, the chunker MUST split it on paragraph/sentence boundaries with controlled overlap while preserving the same `section` heading and `page` provenance on every sub-chunk.
- **Cross-page article**: When an article spans two consecutive pages, chunks MUST record the starting page where the chunk's text begins (and never drop page metadata).
- **Spanish diacritics and punctuation in lexical queries**: Queries with or without Spanish accents (e.g., `empadronamiento`, `declaracion responsable` vs `declaración responsable`, `ruidos`, `vados`) MUST still match Spanish full-text tokens reliably.
- **Query returning zero lexical matches or zero candidates**: When lexical search matches 0 chunks (e.g., purely conceptual phrasing) while semantic search returns matches, RRF MUST still rank the semantic candidates cleanly with `bm25_score = null` and `bm25_rank = null`. When both legs return 0 chunks (e.g., empty corpus or filter excludes all documents), retrieval MUST return an empty list without error.
- **Embedding dimension mismatch**: If an embedding provider returns vectors whose dimension does not match the configured index dimension, ingestion/retrieval MUST fail fast with an explicit diagnostic error rather than corrupting storage.
- **Out-of-order ingestion of document versions**: Ingesting an older year after a newer year in the same `doc_family` MUST NOT erroneously deactivate the newer active revision.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a reproducible generator script that creates 5 synthetic Spanish municipal PDF documents (`ordenanza_fiscal_vados_2025.pdf`, `ordenanza_fiscal_vados_2026.pdf`, `ordenanza_ruidos_obras_menores_2026.pdf`, `catalogo_tramites_municipales_2026.pdf`, `bando_verano_terrazas_2026.pdf`) under `sample_docs/` for the fictional "Ayuntamiento de Ejemplo" with realistic numbered articles, tables, deadlines, schedules, and exceptions.
- **FR-002**: System MUST extract text page by page from PDF files and preserve accurate 1-based page numbers throughout chunking and storage.
- **FR-003**: System MUST segment extracted municipal document text using an article/section-aware chunker that recognizes Spanish legal/administrative headings (such as `Título`, `Capítulo`, `Artículo N`, `Disposición`, `Trámite`/`Ficha`) and avoids splitting articles mid-section unless an article exceeds the maximum chunk length, applying controlled overlap only when splitting oversized sections.
- **FR-004**: System MUST compute a SHA-256 content hash for each ingested document and guarantee idempotent ingestion: re-ingesting a file whose SHA-256 hash already exists MUST NOT create duplicate document or chunk records.
- **FR-005**: System MUST manage regulatory validity (`vigente`) automatically per `doc_family`: within any `doc_family`, the newest revision (highest `year`, or most recently ingested when `year` is equal) MUST be marked `vigente = true` and all other revisions in that family MUST be atomically marked `vigente = false`.
- **FR-006**: System MUST persist documents and their associated chunks with vector representations, Spanish full-text search indexes, and structured metadata (`doc_family`, `title`, `source_filename`, `year`, `vigente`, `content_hash`, `page`, `section`, `chunk_index`, `created_at`).
- **FR-007**: System MUST expose both a reusable Python ingestion service and a CLI command (including a sample-corpus bulk ingestion command) so documents can be ingested locally in a single step.
- **FR-008**: System MUST decouple embedding generation behind a clean provider interface supporting: (a) local zero-cost Ollama embeddings (default `bge-m3`, 1024 dimensions), (b) server-side OpenAI-compatible remote embedding endpoints via `.env`, and (c) a deterministic offline mock provider for unit tests.
- **FR-009**: System MUST execute hybrid search combining semantic similarity ranking and Spanish lexical ranking over the pre-filtered set of chunks (`WHERE vigente = true` by default), and fuse candidate rankings using Reciprocal Rank Fusion (`RRF(d) = sum(1 / (k + rank_i(d)))` with configurable `k`, default `60`).
- **FR-010**: System MUST apply validity filtering before ranking so that inactive/superseded chunks never consume top-K retrieval slots during default active-only searches.
- **FR-011**: System MUST allow callers to override validity filtering (`only_active = false`) for explicit historical lookups and to select retrieval mode (`hybrid`, `vector`, or `bm25`) for ablation and evaluation.
- **FR-012**: System MUST return a structured result for every retrieved chunk containing chunk text, provenance metadata (`document_id`, `title`, `doc_family`, `year`, `vigente`, `page`, `section`, `chunk_index`), and full score breakdown (`vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, `rrf_score`).
- **FR-013**: System MUST provide a containerized local database startup configuration so the persistent store with vector and full-text capabilities can be launched with a single command while remaining compatible with external managed PostgreSQL URLs via `DATABASE_URL`.
- **FR-014**: System MUST provide automated unit tests covering article-aware chunking, SHA-256 idempotency, validity versioning (in-order, reverse-order, and same-year amendment), RRF fusion math, score breakdown completeness, and provider error/dimension validation without requiring external services.

### Key Entities *(include if feature involves data)*

- **Document**: Represents a single revision of a municipal regulation, decree, or procedure catalog. Key attributes: unique identifier, `title`, `doc_family`, `year`, `vigente` (boolean), `source_filename`, `content_hash` (unique SHA-256), page count, and ingestion timestamp.
- **DocumentChunk**: Represents a traceable text segment belonging to exactly one Document. Key attributes: unique identifier, parent `document_id`, `chunk_index`, `page` (1-based), `section` (detected article/procedure heading), `content`, semantic embedding vector, and Spanish full-text searchable representation.
- **RetrievalResult**: Represents a ranked candidate chunk returned by a search query. Key attributes: chunk text and provenance metadata, `vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, `rrf_score`, and the active retrieval mode used.
- **IngestionOutcome**: Represents the structured result of ingesting a PDF. Key attributes: `document_id`, `status` (`ingested` or `skipped_duplicate`), `doc_family`, `year`, `vigente`, `superseded_document_ids`, `page_count`, and `chunk_count`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Running the synthetic corpus generator and bulk ingestion command indexes all 5 sample municipal PDFs cleanly, resulting in exactly 4 active (`vigente = true`) documents and 1 superseded (`vigente = false`, the 2025 curb-cut ordinance) document.
- **SC-002**: Re-running the bulk ingestion command a second time produces 0 newly inserted documents, 0 duplicate chunks, and reports all 5 files as skipped duplicates.
- **SC-003**: 100% of active-only retrieval queries against the indexed sample corpus return 0 chunks from any superseded (`vigente = false`) ordinance, even when the query closely matches language from the 2025 ordinance.
- **SC-004**: 100% of chunks produced from the 5 sample PDFs preserve non-empty `page` (>= 1) and identifiable `section` provenance metadata, and at least 90% of numbered articles fit cleanly within single chunks without mid-article truncation.
- **SC-005**: Hybrid retrieval (`hybrid` mode) returns complete score breakdowns (`vector_score`, `bm25_score`, `rrf_score`) and retrieves relevant passages within the top 5 results for representative single-document, multi-document, and terminology-specific Spanish queries against the sample corpus.
- **SC-006**: 100% of deterministic unit tests for chunking, idempotency, versioning, RRF fusion, and embedding provider contracts pass offline in under 10 seconds with zero external dependencies, and code linting passes with zero warnings or errors.

## Assumptions

- The local default embedding model is `bge-m3` (1024 dimensions) served via Ollama, chosen for strong Spanish legal/administrative retrieval quality; embedding dimension is configurable via environment settings for alternate models.
- All 5 synthetic PDFs are generated deterministically with embedded selectable text (not scanned raster images); OCR for scanned PDFs is out of scope for v1.
- The local database service is started via `docker compose up -d` during local development and integration testing, while unit tests run cleanly without Docker using pure-Python tests and repository fakes/mocks.
- Generation, REST API endpoints, LLM grounding, evaluation datasets, voice ASR, and web UI are explicitly deferred to subsequent specs (`002`, `003`, `004`) and are out of scope for Spec `001`.
