"""Bulk-ingest the synthetic municipal PDFs in sample_docs/ (idempotent).

Usage:
    uv run python -m scripts.ingest_samples
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from civic_rag.config import get_settings
from civic_rag.db import PostgresDocumentRepository, ensure_schema
from civic_rag.embeddings import create_embedding_provider
from civic_rag.ingestion import IngestionService


def ingest_sample_corpus(sample_dir: Path | str = "sample_docs") -> None:
    """Initialize DB schema and ingest all sample PDFs listed in manifest.json."""
    settings = get_settings()
    ensure_schema(settings.database_url, embedding_dimensions=settings.embedding_dimensions)

    repo = PostgresDocumentRepository(settings.database_url)
    embedder = create_embedding_provider(settings)
    service = IngestionService(
        repository=repo,
        embedding_provider=embedder,
        max_chars=settings.chunk_max_chars,
        overlap_chars=settings.chunk_overlap_chars,
    )

    base_dir = Path(sample_dir)
    manifest_path = base_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Missing {manifest_path}. Run `python -m scripts.generate_sample_pdfs` first."
        )

    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(
        f"Ingesting {len(entries)} sample documents using embedding provider "
        f"'{settings.embedding_provider}' ({embedder.model_name}, {embedder.dimensions}d)..."
    )

    for entry in entries:
        pdf_path = base_dir / entry["filename"]
        outcome = service.ingest_pdf_path(
            pdf_path,
            title=entry["title"],
            doc_family=entry["doc_family"],
            year=int(entry["year"]),
        )
        superseded = (
            f" | superseded={outcome.superseded_document_ids}"
            if outcome.superseded_document_ids
            else ""
        )
        print(
            f"  [{outcome.status}] id={outcome.document_id} | {entry['filename']} "
            f"| family={outcome.doc_family} | year={outcome.year} "
            f"| vigente={outcome.vigente} | pages={outcome.page_count} "
            f"| chunks={outcome.chunk_count}{superseded}"
        )

    docs = repo.list_documents(only_active=False)
    active_count = sum(1 for d in docs if d.vigente)
    inactive_count = len(docs) - active_count
    print(
        f"\nCorpus summary: {len(docs)} documents total "
        f"({active_count} active / vigente=True, {inactive_count} superseded / vigente=False)."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest sample municipal PDFs into PostgreSQL.")
    parser.add_argument(
        "--dir",
        default="sample_docs",
        help="Directory containing manifest.json and sample PDFs (default: sample_docs).",
    )
    args = parser.parse_args()
    ingest_sample_corpus(args.dir)


if __name__ == "__main__":
    main()
