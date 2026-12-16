"""Command-line interface for database setup, PDF ingestion, and hybrid retrieval."""

from __future__ import annotations

import argparse
import json
import os
import sys

import uvicorn

from civic_rag.config import get_settings
from civic_rag.db import PostgresDocumentRepository, ensure_schema
from civic_rag.embeddings import create_embedding_provider
from civic_rag.ingestion import IngestionService
from civic_rag.retrieval import HybridRetriever


def _cmd_init_db(_args: argparse.Namespace) -> int:
    settings = get_settings()
    ensure_schema(settings.database_url, embedding_dimensions=settings.embedding_dimensions)
    print(
        f"Database schema initialized successfully (embedding_dimensions={settings.embedding_dimensions})."
    )
    return 0


def _cmd_ingest(args: argparse.Namespace) -> int:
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
    outcome = service.ingest_pdf_path(
        args.pdf,
        title=args.title,
        doc_family=args.doc_family,
        year=args.year,
    )
    print(json.dumps(outcome.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    settings = get_settings()
    repo = PostgresDocumentRepository(settings.database_url)
    embedder = create_embedding_provider(settings)
    retriever = HybridRetriever(
        repository=repo,
        embedding_provider=embedder,
        top_k_vector=settings.retrieval_top_k_vector,
        top_k_bm25=settings.retrieval_top_k_bm25,
        top_k_final=args.top_k,
        rrf_k=settings.rrf_k,
    )
    results = retriever.retrieve(
        args.query,
        top_k=args.top_k,
        only_active=not args.include_historical,
        mode=args.mode,
    )
    if args.json:
        print(
            json.dumps(
                [r.model_dump(mode="json") for r in results],
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not results:
        print("No matching chunks found.")
        return 0

    for idx, item in enumerate(results, start=1):
        vec = f"{item.vector_score:.4f} (#{item.vector_rank})" if item.vector_score is not None else "n/a"
        lex = f"{item.bm25_score:.4f} (#{item.bm25_rank})" if item.bm25_score is not None else "n/a"
        status = "vigente" if item.vigente else "DEROGADA"
        print(
            f"[{idx}] {item.title} | {item.section} | pág. {item.page} | "
            f"{item.year} ({status})"
        )
        print(f"    rrf={item.rrf_score:.6f} | vector={vec} | bm25={lex}")
        preview = item.content.replace("\n", " ")[:220]
        print(f"    {preview}...\n")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    if args.kiosk:
        os.environ["KIOSK_ONLY"] = "true"
        get_settings.cache_clear()
        print(
            f"Starting civic-rag-assistant in KIOSK-ONLY mode on http://{args.host}:{args.port}/ "
            "(/admin, /docs, /api/ingest, and history review APIs disabled)."
        )
    else:
        print(
            f"Starting civic-rag-assistant on http://{args.host}:{args.port}/ "
            "(Citizen Kiosk at / and Management Console at /admin)."
        )
    uvicorn.run(
        "civic_rag.api.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="civic-rag",
        description="Municipal RAG CLI for schema initialization, ingestion, and hybrid search.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-db", help="Initialize PostgreSQL + pgvector schema.")
    p_init.set_defaults(func=_cmd_init_db)

    p_ingest = sub.add_parser("ingest", help="Ingest a municipal PDF with validity versioning.")
    p_ingest.add_argument("pdf", help="Path to PDF file.")
    p_ingest.add_argument("--title", required=True, help="Human-readable document title.")
    p_ingest.add_argument("--doc-family", required=True, help="Logical document family identifier.")
    p_ingest.add_argument("--year", required=True, type=int, help="Regulatory edition year.")
    p_ingest.set_defaults(func=_cmd_ingest)

    p_search = sub.add_parser("search", help="Run hybrid, vector, or BM25 retrieval.")
    p_search.add_argument("query", help="User question or search query.")
    p_search.add_argument("--top-k", type=int, default=5, help="Number of results to return.")
    p_search.add_argument(
        "--mode",
        choices=("hybrid", "vector", "bm25"),
        default="hybrid",
        help="Retrieval mode.",
    )
    p_search.add_argument(
        "--include-historical",
        action="store_true",
        help="Include superseded (vigente=false) documents.",
    )
    p_search.add_argument("--json", action="store_true", help="Emit raw JSON output.")
    p_search.set_defaults(func=_cmd_search)

    p_serve = sub.add_parser("serve", help="Run the FastAPI web server (supports --kiosk lock-down).")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_serve.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload for local dev.")
    p_serve.add_argument(
        "--kiosk",
        action="store_true",
        help="Lock down server to public Citizen Kiosk mode (disables /admin, /docs, and management APIs).",
    )
    p_serve.set_defaults(func=_cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
