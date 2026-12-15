# Data Model: Core Municipal Document Ingestion & Hybrid Retrieval

## PostgreSQL Schema (`civic_rag.db.schema`)

### Extensions & Functions

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE OR REPLACE FUNCTION public.civic_unaccent(input_text text)
RETURNS text
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
    SELECT public.unaccent('public.unaccent', coalesce(input_text, ''));
$$;
```

### Table: `documents`

Stores one row per distinct regulatory document revision (uniquely identified by its SHA-256 `content_hash`).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Internal document identifier |
| `title` | `TEXT` | `NOT NULL` | Human-readable document title |
| `doc_family` | `TEXT` | `NOT NULL` | Logical regulatory family (e.g., `ordenanza_fiscal_vados`) |
| `year` | `INTEGER` | `NOT NULL, CHECK (year >= 1900 AND year <= 2100)` | Regulatory edition year |
| `vigente` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Whether this revision is currently active |
| `source_filename` | `TEXT` | `NOT NULL` | Original PDF filename |
| `content_hash` | `CHAR(64)` | `NOT NULL UNIQUE` | SHA-256 hex digest of raw PDF bytes (idempotency key) |
| `page_count` | `INTEGER` | `NOT NULL CHECK (page_count >= 1)` | Number of pages extracted |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | UTC ingestion timestamp |

**Indexes**:
- `idx_documents_family_year` on `(doc_family, year DESC)`
- `idx_documents_vigente` partial index on `(doc_family)` `WHERE vigente = true`
- `uq_documents_active_family` unique partial index on `(doc_family)` `WHERE vigente = true` — database-level guarantee that at most one revision per `doc_family` is active at any time.

### Table: `document_chunks`

Stores article/section-aware chunks linked to their parent document with both semantic vector and Spanish full-text representations.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `BIGSERIAL` | `PRIMARY KEY` | Internal chunk identifier |
| `document_id` | `BIGINT` | `NOT NULL REFERENCES documents(id) ON DELETE CASCADE` | Parent document |
| `chunk_index` | `INTEGER` | `NOT NULL CHECK (chunk_index >= 0)` | 0-based order within document |
| `page` | `INTEGER` | `NOT NULL CHECK (page >= 1)` | 1-based starting PDF page |
| `section` | `TEXT` | `NOT NULL` | Detected article/section/procedure heading |
| `content` | `TEXT` | `NOT NULL` | Chunk text body |
| `embedding` | `vector(<EMBEDDING_DIMENSIONS>)` | `NOT NULL` | Dense semantic embedding (default 1024d for `bge-m3`) |
| `tsv` | `tsvector` | `GENERATED ALWAYS AS (setweight(to_tsvector('spanish', public.civic_unaccent(section)), 'A') \|\| setweight(to_tsvector('spanish', public.civic_unaccent(content)), 'B')) STORED` | Weighted accent-insensitive Spanish full-text search vector |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | UTC insertion timestamp |

**Constraints & Indexes**:
- `UNIQUE (document_id, chunk_index)`
- `idx_chunks_document_id` on `(document_id)`
- `idx_chunks_tsv_gin` `USING GIN (tsv)`
- `idx_chunks_embedding_hnsw` `USING hnsw (embedding vector_cosine_ops)`

## Python Domain Models (`civic_rag.models`)

- `RetrievalMode`: `Literal["hybrid", "vector", "bm25"]`
- `DocumentMetadata`: input metadata (`title`, `doc_family`, `year`, `source_filename`)
- `DocumentRecord`: persisted document summary (`id`, `title`, `doc_family`, `year`, `vigente`, `source_filename`, `content_hash`, `page_count`, `chunk_count`, `created_at`)
- `PageText`: `(page: int, text: str)`
- `ChunkDraft`: `(chunk_index: int, page: int, section: str, content: str)`
- `SearchHit`: raw single-leg candidate (`chunk_id`, `document_id`, `title`, `doc_family`, `year`, `vigente`, `page`, `section`, `chunk_index`, `content`, `score`, `rank`)
- `RetrievalResult`: fused candidate with provenance + full score breakdown (`vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, `rrf_score`, `retrieval_mode`)
- `IngestionOutcome`: (`document_id`, `status: Literal["ingested", "skipped_duplicate"]`, `title`, `doc_family`, `year`, `vigente`, `superseded_document_ids: list[int]`, `page_count`, `chunk_count`, `content_hash`)
