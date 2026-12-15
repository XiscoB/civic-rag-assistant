"""Post-generation citation resolution and strict anti-fabrication validator."""

from __future__ import annotations

from collections.abc import Sequence

from civic_rag.models import Citation, RetrievalResult


def format_citation_label(chunk: RetrievalResult) -> str:
    """Format a traceable citation label: `[Documento, sección/artículo, pág. Y]`."""
    return f"[{chunk.title}, {chunk.section}, pág. {chunk.page}]"


def validate_and_resolve_citations(
    raw_cited_ids: object,
    retrieved_chunks: Sequence[RetrievalResult],
) -> tuple[list[Citation], list[object]]:
    """Validate LLM-emitted chunk IDs strictly against retrieved chunks.

    Returns:
        `(valid_citations, invalid_ids)` where `invalid_ids` contains any fabricated,
        out-of-context, or non-integer chunk identifier.
    """
    if not isinstance(raw_cited_ids, list):
        return [], [raw_cited_ids] if raw_cited_ids is not None else []

    by_id = {chunk.chunk_id: chunk for chunk in retrieved_chunks}
    seen: set[int] = set()
    valid: list[Citation] = []
    invalid: list[object] = []

    for raw_id in raw_cited_ids:
        if isinstance(raw_id, bool):
            invalid.append(raw_id)
            continue
        try:
            chunk_id = int(raw_id)
        except (TypeError, ValueError):
            invalid.append(raw_id)
            continue

        chunk = by_id.get(chunk_id)
        if chunk is None:
            invalid.append(raw_id)
            continue

        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        valid.append(
            Citation(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                title=chunk.title,
                doc_family=chunk.doc_family,
                year=chunk.year,
                section=chunk.section,
                page=chunk.page,
                label=format_citation_label(chunk),
            )
        )

    return valid, invalid
