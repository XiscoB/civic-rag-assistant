# Implementation Plan: Core Municipal Document Ingestion & Hybrid Retrieval

**Branch**: `001-rag-core-ingestion` | **Date**: 2026-12-15 | **Spec**: [spec.md](file:///d:/DevStuff/civic-rag-assistant/specs/001-rag-core-ingestion/spec.md)

**Input**: Feature specification from `/specs/001-rag-core-ingestion/spec.md`

## Summary

Implement the foundational, framework-free municipal RAG storage, ingestion, embedding, and hybrid retrieval core in clean Python 3.12+ and PostgreSQL 16 + `pgvector`. Key capabilities include a reproducible generator for 5 synthetic Spanish municipal PDFs, page-by-page PDF extraction with article/section-aware chunking, SHA-256 idempotent ingestion with order-independent regulatory validity (`vigente`) versioning per `doc_family`, pluggable embedding providers (Ollama `bge-m3` default, OpenAI-compatible remote, and deterministic mock), and SQL pre-filtered hybrid search combining cosine vector similarity (`pgvector` HNSW) with accent-insensitive Spanish full-text search (`tsvector` + GIN + `ts_rank_cd`) fused via Reciprocal Rank Fusion (RRF).

## Technical Context

**Language/Version**: Python 3.12+ (managed via `uv`)

**Primary Dependencies**: `psycopg[binary,pool]` (v3), `pgvector`, `pypdf`, `pydantic` v2, `pydantic-settings`, `httpx`; dev dependency `fpdf2` for synthetic PDF generation, `pytest` and `ruff` for verification

**Storage**: PostgreSQL 16 + `pgvector` + `unaccent` via `docker-compose.yml` (`pgvector/pgvector:pg16`), compatible with managed Postgres (e.g., Neon) via `DATABASE_URL`

**Testing**: `pytest` (fast offline unit suite + `@pytest.mark.integration` suite against real Docker Postgres + `pgvector`) and `ruff check`

**Target Platform**: Cross-platform local dev (Windows/macOS/Linux) with Docker Compose and Ollama; CI on Linux (`ubuntu-latest`)

**Project Type**: Python library + CLI package (`src/civic_rag`) designed to host FastAPI REST API and web UI in subsequent specs

**Performance Goals**: Offline unit test suite < 10s; hybrid retrieval query < 150ms on local Docker Postgres over sample municipal corpus

**Constraints**: Zero black-box RAG frameworks (no LangChain/LlamaIndex); zero external cost for local defaults; strict server-side-only credentials; 100% synthetic municipal corpus

**Scale/Scope**: Spec 001 delivers core storage, ingestion, embeddings, hybrid retrieval, sample corpus generator (5 Spanish PDFs), CLI, and unit + integration tests

## Constitution Check

*GATE: Passed before implementation.*

- **I. Groundedness & Mandatory Abstention**: Supported by preserving exact document/article/page provenance and full per-chunk score breakdowns (`vector_score`, `bm25_score`, `rrf_score`) required by Spec 002's evidence threshold and abstention checks.
- **II. Verifiable Inline Citations**: Every stored chunk carries immutable `document_id`, `title`, `doc_family`, `year`, `page`, and `section` metadata needed to construct and validate `[Documento, art. X, pág. Y]` citations.
- **III. Transparent, Framework-Free RAG Core**: All PDF extraction, article-aware chunking, SHA-256 hashing, SQL hybrid queries, and RRF fusion are implemented directly in clean Python and explicit SQL without LangChain or LlamaIndex.
- **IV. Local-First, Zero-Cost & Server-Side Credentials**: Runs locally with Docker `pgvector/pgvector:pg16` + Ollama (`bge-m3`, 1024d). OpenAI-compatible remote embeddings read credentials exclusively from `.env`.
- **V. Regulatory Validity Control & Idempotent Ingestion**: Enforced via unique `content_hash` (SHA-256) on `documents`, transactional `doc_family` version resolution (`vigente`), and SQL `WHERE d.vigente = true` filtering applied before both vector and lexical ranking.
- **VI. Synthetic Public Corpus Only**: `scripts/generate_sample_pdfs.py` generates 5 realistic Spanish municipal PDFs exclusively for the fictional "Ayuntamiento de Ejemplo" with zero real municipality or personal data.
- **VII. Verifiable Evaluation & Reproducible CI**: Deterministic mock embedding provider and in-memory repository fake allow full unit testing of chunking, idempotency, versioning, RRF, and hybrid retrieval offline in CI without Docker or Ollama, complemented by real integration tests against Docker Postgres + Ollama locally.

## Project Structure

### Documentation (this feature)

```text
specs/001-rag-core-ingestion/
├── spec.md              # Feature specification
├── plan.md              # This implementation plan
├── data-model.md        # Database schema, indexes, and domain entities
├── tasks.md             # Dependency-ordered actionable tasks
└── checklists/
    └── requirements.md  # Spec quality validation checklist
```

### Source Code (repository root)

```text
docker-compose.yml
sample_docs/
├── manifest.json
├── ordenanza_fiscal_vados_2025.pdf
├── ordenanza_fiscal_vados_2026.pdf
├── ordenanza_ruidos_obras_menores_2026.pdf
├── catalogo_tramites_municipales_2026.pdf
└── bando_verano_terrazas_2026.pdf

scripts/
├── __init__.py
├── generate_sample_pdfs.py
└── ingest_samples.py

src/civic_rag/
├── __init__.py
├── config.py
├── models.py
├── cli.py
├── db/
│   ├── __init__.py
│   ├── schema.py
│   └── repository.py
├── embeddings/
│   ├── __init__.py
│   ├── base.py
│   ├── ollama.py
│   ├── openai_compat.py
│   ├── mock.py
│   └── factory.py
├── ingestion/
│   ├── __init__.py
│   ├── pdf_extractor.py
│   ├── chunker.py
│   └── service.py
└── retrieval/
    ├── __init__.py
    ├── rrf.py
    └── hybrid.py

tests/
├── unit/
│   ├── test_chunker.py
│   ├── test_embeddings.py
│   ├── test_rrf.py
│   ├── test_ingestion_service.py
│   └── test_hybrid_retriever.py
└── integration/
    └── test_postgres_hybrid_rag.py
```

**Structure Decision**: Single `src/civic_rag/` package layout with focused subpackages (`db`, `embeddings`, `ingestion`, `retrieval`) so Spec 002 (`generation/`, `api/`, `evals/`) and Spec 003 (`asr/`, `web/`) plug in cleanly without reorganizing existing modules.

## Key Design Decisions

1. **Accent-Insensitive Spanish Full-Text Search in PostgreSQL**:
   - Enable `vector` and `unaccent` extensions plus an `IMMUTABLE` SQL wrapper `civic_unaccent(text)` so `document_chunks.tsv` can be a `GENERATED ALWAYS AS (...) STORED` column weighting `section` (`A`) and `content` (`B`) with the `'spanish'` dictionary.
   - Convert natural-language citizen queries to an `OR`-joined Spanish `tsquery` (`replace(plainto_tsquery('spanish', civic_unaccent(%s))::text, ' & ', ' | ')::tsquery`) scored with `ts_rank_cd(c.tsv, q.tsq, 32)` so conversational phrasing never collapses to zero matches while dense multi-term matches rank highest.
2. **Pre-Filtered Hybrid Search + Pure-Python RRF**:
   - Execute vector top-K (`1 - (c.embedding <=> %s::vector)`) and lexical top-K (`ts_rank_cd`) independently in PostgreSQL with `WHERE d.vigente = true` (when `only_active=True`) applied prior to ranking.
   - Fuse both ranked lists in `civic_rag.retrieval.rrf` (`RRF(d) = sum(1 / (k + rank_i))`, default `k=60`) so the fusion logic is 100% unit-testable, deterministic, and returns complete per-chunk diagnostics (`vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, `rrf_score`).
3. **Order-Independent Validity Versioning**:
   - Inside a single DB transaction upon inserting a new document in `doc_family`:
     - If no existing document in `doc_family` has a strictly higher `year`, mark all existing documents in `doc_family` as `vigente = false` and insert the new document as `vigente = true` (covers both newer year upgrades and same-year amendments).
     - If an existing document in `doc_family` already has a strictly higher `year`, insert the older document as `vigente = false` without altering the active newer document.
4. **Article/Section-Aware Municipal Chunker**:
   - Detect Spanish municipal structure markers (`TÍTULO`, `CAPÍTULO`, `SECCIÓN`, `ARTÍCULO N`, `DISPOSICIÓN ...`, `TRÁMITE N`, `FICHA N`, `ANEXO`) across extracted page text while tracking 1-based page boundaries.
   - Keep each article/section intact as a single chunk whenever within `max_chars` (default `1400` chars); split oversized articles on paragraph/sentence boundaries with controlled overlap (`overlap_chars = 180`), inheriting the same `section` heading and starting `page`.

## Complexity Tracking

No constitution violations; no extra abstraction layers beyond clean provider/repository protocols required for offline unit testing and pluggable embeddings.
