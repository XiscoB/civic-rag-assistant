"""Page-by-page PDF text extraction and SHA-256 content hashing."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from civic_rag.models import PageText


class EmptyDocumentError(ValueError):
    """Raised when a PDF contains no extractable text (e.g., empty or scanned image)."""


def compute_sha256(data: bytes) -> str:
    """Return the lowercase 64-char SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def _extract_reader(reader: PdfReader, source_label: str) -> list[PageText]:
    pages: list[PageText] = []
    for page_num, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = _normalize_page_text(raw_text)
        pages.append(PageText(page=page_num, text=cleaned))

    if not pages or not any(p.text.strip() for p in pages):
        raise EmptyDocumentError(
            f"No extractable text found in PDF '{source_label}'. "
            "Scanned image PDFs without a text layer are not supported."
        )
    return pages


def _normalize_page_text(text: str) -> str:
    """Normalize line endings and collapse trailing whitespace per line."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    return "\n".join(lines).strip()


def extract_pdf_pages(pdf_path: Path | str) -> tuple[list[PageText], str]:
    """Extract 1-based page texts and SHA-256 hash from a PDF file on disk."""
    path = Path(pdf_path)
    raw_bytes = path.read_bytes()
    return extract_pdf_pages_from_bytes(raw_bytes, source_label=path.name)


def extract_pdf_pages_from_bytes(
    raw_bytes: bytes,
    *,
    source_label: str = "uploaded.pdf",
) -> tuple[list[PageText], str]:
    """Extract 1-based page texts and SHA-256 hash from in-memory PDF bytes."""
    if not raw_bytes:
        raise EmptyDocumentError(f"PDF '{source_label}' is empty (0 bytes).")
    content_hash = compute_sha256(raw_bytes)
    reader = PdfReader(BytesIO(raw_bytes))
    pages = _extract_reader(reader, source_label=source_label)
    return pages, content_hash
