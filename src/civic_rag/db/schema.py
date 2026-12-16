"""PostgreSQL + pgvector schema definition and idempotent initialization."""

from __future__ import annotations

import psycopg


def build_schema_sql(embedding_dimensions: int = 1024) -> list[str]:
    """Return ordered idempotent DDL statements for PostgreSQL + pgvector + Spanish FTS."""
    if embedding_dimensions < 8 or embedding_dimensions > 4096:
        raise ValueError(f"embedding_dimensions must be between 8 and 4096, got {embedding_dimensions}")

    return [
        "CREATE EXTENSION IF NOT EXISTS vector;",
        "CREATE EXTENSION IF NOT EXISTS unaccent;",
        """
        CREATE OR REPLACE FUNCTION public.civic_unaccent(input_text text)
        RETURNS text
        LANGUAGE sql
        IMMUTABLE
        PARALLEL SAFE
        AS $$
            SELECT public.unaccent('public.unaccent'::regdictionary, coalesce(input_text, ''));
        $$;
        """,
        """
        CREATE TABLE IF NOT EXISTS documents (
            id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            doc_family TEXT NOT NULL,
            year INTEGER NOT NULL CHECK (year >= 1900 AND year <= 2100),
            vigente BOOLEAN NOT NULL DEFAULT TRUE,
            source_filename TEXT NOT NULL,
            content_hash CHAR(64) NOT NULL UNIQUE,
            page_count INTEGER NOT NULL CHECK (page_count >= 1),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_documents_family_year
            ON documents (doc_family, year DESC);
        """,
        """
        CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_active_family
            ON documents (doc_family)
            WHERE vigente = TRUE;
        """,
        f"""
        CREATE TABLE IF NOT EXISTS document_chunks (
            id BIGSERIAL PRIMARY KEY,
            document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
            page INTEGER NOT NULL CHECK (page >= 1),
            section TEXT NOT NULL,
            content TEXT NOT NULL,
            embedding vector({embedding_dimensions}) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('spanish', public.civic_unaccent(section)), 'A') ||
                setweight(to_tsvector('spanish', public.civic_unaccent(content)), 'B')
            ) STORED,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (document_id, chunk_index)
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_chunks_document_id
            ON document_chunks (document_id);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_chunks_tsv_gin
            ON document_chunks USING GIN (tsv);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
            ON document_chunks USING hnsw (embedding vector_cosine_ops);
        """,
        """
        CREATE TABLE IF NOT EXISTS query_logs (
            id BIGSERIAL PRIMARY KEY,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            channel TEXT NOT NULL DEFAULT 'citizen_kiosk',
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            grounded BOOLEAN NOT NULL,
            abstained BOOLEAN NOT NULL,
            confidence DOUBLE PRECISION NOT NULL,
            abstention_reason TEXT,
            retrieval_mode TEXT NOT NULL DEFAULT 'hybrid',
            reranked BOOLEAN NOT NULL DEFAULT FALSE,
            only_active BOOLEAN NOT NULL DEFAULT TRUE,
            latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
            citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            retrieved_chunks_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            escalation_draft_json JSONB,
            suggested_department TEXT,
            ticket_code TEXT UNIQUE,
            citizen_name TEXT,
            citizen_contact TEXT,
            review_status TEXT NOT NULL DEFAULT 'none',
            staff_notes TEXT,
            reviewed_at TIMESTAMPTZ
        );
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_query_logs_created_at
            ON query_logs (created_at DESC);
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_query_logs_review_status
            ON query_logs (review_status, created_at DESC);
        """,
    ]


def ensure_schema(database_url: str, embedding_dimensions: int = 1024) -> None:
    """Create extensions, helper functions, tables, and indexes idempotently."""
    statements = build_schema_sql(embedding_dimensions=embedding_dimensions)
    with psycopg.connect(database_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
        conn.commit()
