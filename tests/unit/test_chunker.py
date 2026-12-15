"""Unit tests for Spanish municipal article-aware chunking and PDF extraction."""

from __future__ import annotations

from pathlib import Path

import pytest

from civic_rag.ingestion import (
    EmptyDocumentError,
    chunk_municipal_pages,
    extract_pdf_pages,
    extract_pdf_pages_from_bytes,
)
from civic_rag.models import PageText


def test_chunker_preserves_articles_and_pages_and_strips_footers() -> None:
    pages = [
        PageText(
            page=1,
            text=(
                "CAPÍTULO I. DISPOSICIONES GENERALES\n"
                "Artículo 1. Objeto\n"
                "Esta ordenanza regula el aprovechamiento especial de la vía pública.\n"
                "Ayuntamiento de Ejemplo — Página 1 de 2"
            ),
        ),
        PageText(
            page=2,
            text=(
                "Artículo 2. Tarifas\n"
                "Zona A: 45,00 euros por metro lineal y año.\n"
                "Disposición Derogatoria Única\n"
                "Queda derogada la ordenanza del ejercicio 2025.\n"
                "Página 2 de 2"
            ),
        ),
    ]

    chunks = chunk_municipal_pages(pages, max_chars=1400, overlap_chars=180)
    assert len(chunks) == 3

    assert chunks[0].section == "Artículo 1. Objeto"
    assert chunks[0].page == 1
    assert "CAPÍTULO I" in chunks[0].content
    assert "Página 1 de 2" not in chunks[0].content

    assert chunks[1].section == "Artículo 2. Tarifas"
    assert chunks[1].page == 2
    assert "45,00 euros" in chunks[1].content

    assert chunks[2].section == "Disposición Derogatoria Única"
    assert chunks[2].page == 2
    assert "Página 2 de 2" not in chunks[2].content


def test_chunker_splits_oversized_article_with_overlap_and_same_section() -> None:
    paragraphs = [f"Apartado {i}. Norma detallada sobre tarifas municipales y condiciones de acceso." for i in range(1, 16)]
    pages = [
        PageText(
            page=2,
            text="Artículo 4. Cuota tributaria extensa\n" + "\n".join(paragraphs),
        )
    ]

    chunks = chunk_municipal_pages(pages, max_chars=300, overlap_chars=80)
    assert len(chunks) >= 3
    assert all(c.section == "Artículo 4. Cuota tributaria extensa" for c in chunks)
    assert all(c.page == 2 for c in chunks)
    # Verify controlled overlap carries text from the end of chunk 0 into chunk 1
    last_line_first = chunks[0].content.splitlines()[-1]
    assert last_line_first in chunks[1].content


def test_chunker_tracks_starting_page_for_cross_page_article() -> None:
    pages = [
        PageText(page=1, text="Artículo 3. Horarios\nDe lunes a viernes de 08:00 a 20:00 horas."),
        PageText(page=2, text="Los sábados de 09:30 a 14:00 horas sin maquinaria pesada."),
    ]
    chunks = chunk_municipal_pages(pages, max_chars=1400, overlap_chars=100)
    assert len(chunks) == 1
    assert chunks[0].page == 1
    assert "sábados" in chunks[0].content


def test_empty_pdf_bytes_raises_empty_document_error() -> None:
    with pytest.raises(EmptyDocumentError):
        extract_pdf_pages_from_bytes(b"", source_label="empty.pdf")


def test_generated_sample_pdfs_chunk_cleanly() -> None:
    sample_dir = Path("sample_docs")
    pdf_files = sorted(sample_dir.glob("*.pdf"))
    assert len(pdf_files) == 5

    for pdf_path in pdf_files:
        pages, digest = extract_pdf_pages(pdf_path)
        assert len(digest) == 64
        assert len(pages) >= 2
        chunks = chunk_municipal_pages(pages)
        assert len(chunks) >= 5
        assert all(c.page >= 1 and c.section.strip() for c in chunks)
