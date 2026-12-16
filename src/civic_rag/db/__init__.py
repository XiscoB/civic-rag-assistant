"""Database schema management and PostgreSQL repository layer."""

from civic_rag.db.history_repository import (
    InMemoryQueryHistoryRepository,
    PostgresQueryHistoryRepository,
    QueryHistoryRepository,
)
from civic_rag.db.repository import DocumentRepository, PostgresDocumentRepository
from civic_rag.db.schema import build_schema_sql, ensure_schema

__all__ = [
    "DocumentRepository",
    "InMemoryQueryHistoryRepository",
    "PostgresDocumentRepository",
    "PostgresQueryHistoryRepository",
    "QueryHistoryRepository",
    "build_schema_sql",
    "ensure_schema",
]
