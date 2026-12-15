"""Repository protocol and PostgreSQL + pgvector implementation."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from civic_rag.models import ChunkDraft, DocumentMetadata, DocumentRecord, SearchHit


class DocumentRepository(Protocol):
    """Persistence and single-leg search contract for municipal documents and chunks."""

    def get_by_content_hash(self, content_hash: str) -> DocumentRecord | None: ...

    def save_document_with_chunks(
        self,
        metadata: DocumentMetadata,
        content_hash: str,
        page_count: int,
        chunks: Sequence[ChunkDraft],
        embeddings: Sequence[list[float]],
    ) -> tuple[DocumentRecord, list[int]]:
        """Persist a new document revision and its chunks atomically.

        Returns:
            (saved_document_record, superseded_document_ids)
        """
        ...

    def list_documents(self, *, only_active: bool = False) -> list[DocumentRecord]: ...

    def search_vector(
        self,
        query_embedding: list[float],
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]: ...

    def search_bm25(
        self,
        query_text: str,
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]: ...

    def check_health(self) -> bool: ...


class PostgresDocumentRepository:
    """Direct psycopg v3 + pgvector repository with SQL pre-filtered hybrid search."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def _connect(self, *, register_pgvector: bool = True) -> psycopg.Connection:
        conn = psycopg.connect(self._database_url, row_factory=dict_row)
        if register_pgvector:
            register_vector(conn)
        return conn

    def check_health(self) -> bool:
        """Verify PostgreSQL connectivity and pgvector extension availability."""
        try:
            with self._connect(register_pgvector=False) as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') AS ok;"
                )
                row = cur.fetchone()
                return bool(row and row["ok"])
        except psycopg.Error:
            return False

    def get_by_content_hash(self, content_hash: str) -> DocumentRecord | None:
        """Return an existing document by SHA-256 content hash, or None if not present."""
        query = """
            SELECT
                d.id,
                d.title,
                d.doc_family,
                d.year,
                d.vigente,
                d.source_filename,
                trim(d.content_hash) AS content_hash,
                d.page_count,
                COUNT(c.id)::int AS chunk_count,
                d.created_at
            FROM documents d
            LEFT JOIN document_chunks c ON c.document_id = d.id
            WHERE d.content_hash = %s
            GROUP BY d.id;
        """
        with self._connect(register_pgvector=False) as conn, conn.cursor() as cur:
            cur.execute(query, (content_hash,))
            row = cur.fetchone()
            return DocumentRecord(**row) if row else None

    def save_document_with_chunks(
        self,
        metadata: DocumentMetadata,
        content_hash: str,
        page_count: int,
        chunks: Sequence[ChunkDraft],
        embeddings: Sequence[list[float]],
    ) -> tuple[DocumentRecord, list[int]]:
        """Atomically insert document + chunks and resolve doc_family validity (`vigente`).

        Versioning rule (order-independent):
        - If an existing revision in the same `doc_family` has a strictly higher `year`,
          the incoming older document is stored with `vigente = FALSE` and no existing
          revisions are changed.
        - Otherwise (higher year or same-year amendment), all currently active revisions in
          `doc_family` are marked `vigente = FALSE` and the new revision is stored with
          `vigente = TRUE`.
        """
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Chunk count ({len(chunks)}) does not match embedding count ({len(embeddings)})."
            )
        if not chunks:
            raise ValueError("Cannot persist a document with zero chunks.")

        with self._connect(register_pgvector=True) as conn:
            with conn.cursor() as cur:
                # Lock family rows to serialize concurrent revisions cleanly.
                cur.execute(
                    """
                    SELECT id, year, vigente
                    FROM documents
                    WHERE doc_family = %s
                    FOR UPDATE;
                    """,
                    (metadata.doc_family,),
                )
                existing_rows = cur.fetchall()
                max_existing_year = max((row["year"] for row in existing_rows), default=None)

                superseded_ids: list[int] = []
                if max_existing_year is not None and max_existing_year > metadata.year:
                    new_vigente = False
                else:
                    new_vigente = True
                    active_ids = [int(row["id"]) for row in existing_rows if row["vigente"]]
                    if active_ids:
                        cur.execute(
                            """
                            UPDATE documents
                            SET vigente = FALSE
                            WHERE id = ANY(%s)
                            RETURNING id;
                            """,
                            (active_ids,),
                        )
                        superseded_ids = [int(r["id"]) for r in cur.fetchall()]

                cur.execute(
                    """
                    INSERT INTO documents (
                        title, doc_family, year, vigente, source_filename, content_hash, page_count
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING
                        id,
                        title,
                        doc_family,
                        year,
                        vigente,
                        source_filename,
                        trim(content_hash) AS content_hash,
                        page_count,
                        created_at;
                    """,
                    (
                        metadata.title,
                        metadata.doc_family,
                        metadata.year,
                        new_vigente,
                        metadata.source_filename,
                        content_hash,
                        page_count,
                    ),
                )
                doc_row = cur.fetchone()
                assert doc_row is not None
                document_id = int(doc_row["id"])

                cur.executemany(
                    """
                    INSERT INTO document_chunks (
                        document_id, chunk_index, page, section, content, embedding
                    )
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    [
                        (
                            document_id,
                            chunk.chunk_index,
                            chunk.page,
                            chunk.section,
                            chunk.content,
                            embedding,
                        )
                        for chunk, embedding in zip(chunks, embeddings, strict=True)
                    ],
                )

            conn.commit()

        record = DocumentRecord(**doc_row, chunk_count=len(chunks))
        return record, superseded_ids

    def list_documents(self, *, only_active: bool = False) -> list[DocumentRecord]:
        """List indexed documents ordered by family, active status, and descending year."""
        where_clause = "WHERE d.vigente = TRUE" if only_active else ""
        query = f"""
            SELECT
                d.id,
                d.title,
                d.doc_family,
                d.year,
                d.vigente,
                d.source_filename,
                trim(d.content_hash) AS content_hash,
                d.page_count,
                COUNT(c.id)::int AS chunk_count,
                d.created_at
            FROM documents d
            LEFT JOIN document_chunks c ON c.document_id = d.id
            {where_clause}
            GROUP BY d.id
            ORDER BY d.doc_family ASC, d.vigente DESC, d.year DESC, d.id DESC;
        """
        with self._connect(register_pgvector=False) as conn, conn.cursor() as cur:
            cur.execute(query)
            return [DocumentRecord(**row) for row in cur.fetchall()]

    def search_vector(
        self,
        query_embedding: list[float],
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        """Execute cosine-similarity vector search with SQL validity pre-filtering."""
        if top_k <= 0:
            return []

        where_clause = "WHERE d.vigente = TRUE" if only_active else ""
        query = f"""
            SELECT
                c.id AS chunk_id,
                d.id AS document_id,
                d.title,
                d.doc_family,
                d.year,
                d.vigente,
                c.page,
                c.section,
                c.chunk_index,
                c.content,
                (1.0 - (c.embedding <=> %s::vector))::float8 AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            {where_clause}
            ORDER BY c.embedding <=> %s::vector ASC, c.id ASC
            LIMIT %s;
        """
        with self._connect(register_pgvector=True) as conn, conn.cursor() as cur:
            cur.execute(query, (query_embedding, query_embedding, top_k))
            rows = cur.fetchall()

        return [
            SearchHit(
                chunk_id=int(row["chunk_id"]),
                document_id=int(row["document_id"]),
                title=row["title"],
                doc_family=row["doc_family"],
                year=int(row["year"]),
                vigente=bool(row["vigente"]),
                page=int(row["page"]),
                section=row["section"],
                chunk_index=int(row["chunk_index"]),
                content=row["content"],
                score=float(row["score"]),
                rank=idx,
            )
            for idx, row in enumerate(rows, start=1)
        ]

    def search_bm25(
        self,
        query_text: str,
        *,
        top_k: int,
        only_active: bool = True,
    ) -> list[SearchHit]:
        """Execute accent-insensitive Spanish lexical search with SQL validity pre-filtering.

        Uses OR-expanded Spanish lexemes from `plainto_tsquery` so conversational citizen
        questions match relevant municipal terminology while `ts_rank_cd` (cover density,
        normalized with flag 32) ranks dense multi-term matches highest.
        """
        cleaned = query_text.strip()
        if top_k <= 0 or not cleaned:
            return []

        validity_filter = "AND d.vigente = TRUE" if only_active else ""
        query = f"""
            WITH q AS (
                SELECT NULLIF(
                    replace(
                        plainto_tsquery('spanish', public.civic_unaccent(%s))::text,
                        ' & ',
                        ' | '
                    ),
                    ''
                )::tsquery AS tsq
            )
            SELECT
                c.id AS chunk_id,
                d.id AS document_id,
                d.title,
                d.doc_family,
                d.year,
                d.vigente,
                c.page,
                c.section,
                c.chunk_index,
                c.content,
                ts_rank_cd(c.tsv, q.tsq, 32)::float8 AS score
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            CROSS JOIN q
            WHERE q.tsq IS NOT NULL
              AND c.tsv @@ q.tsq
              {validity_filter}
            ORDER BY score DESC, c.id ASC
            LIMIT %s;
        """
        with self._connect(register_pgvector=False) as conn, conn.cursor() as cur:
            cur.execute(query, (cleaned, top_k))
            rows = cur.fetchall()

        return [
            SearchHit(
                chunk_id=int(row["chunk_id"]),
                document_id=int(row["document_id"]),
                title=row["title"],
                doc_family=row["doc_family"],
                year=int(row["year"]),
                vigente=bool(row["vigente"]),
                page=int(row["page"]),
                section=row["section"],
                chunk_index=int(row["chunk_index"]),
                content=row["content"],
                score=float(row["score"]),
                rank=idx,
            )
            for idx, row in enumerate(rows, start=1)
        ]
