"""Article- and section-aware chunker tailored for Spanish municipal regulations."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from civic_rag.models import ChunkDraft, PageText

# Primary normative section boundaries (start a new chunk)
_SECTION_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:art[íi]culo|art\.)\s+\d+(?:º|°|\s*(?:bis|ter|qu[áa]ter))?(?:\s*[.:\-\u2013\u2014]\s*.*)?|"
    r"disposici[óo]n\s+(?:adicional|transitoria|derogatoria|final)(?:\s+[a-záéíóúñ0-9º°]+)?(?:\s*[.:\-\u2013\u2014]\s*.*)?|"
    r"(?:tr[áa]mite|ficha)\s+\d+(?:\s*[.:\-\u2013\u2014]\s*.*)?|"
    r"anexo(?:\s+[ivxlcdm0-9]+)?(?:\s*[.:\-\u2013\u2014]\s*.*)?"
    r")$",
    re.IGNORECASE,
)

# Higher-level grouping headers that should stay attached to the following article rather than orphan
_GROUP_HEADING_RE = re.compile(
    r"^(?:t[íi]tulo|cap[íi]tulo|secci[óo]n)\s+[ivxlcdm0-9]+(?:\s*[.:\-\u2013\u2014]\s*.*)?$",
    re.IGNORECASE,
)

# Common PDF footer patterns to exclude from chunk noise
_FOOTER_RE = re.compile(
    r"^(?:p[áa]gina\s+\d+\s*(?:de|/)\s*\d+|ayuntamiento\s+de\s+ejemplo\s*[—\-|]\s*p[áa]gina\s+\d+.*)$",
    re.IGNORECASE,
)


@dataclass(slots=True)
class _IndexedLine:
    page: int
    text: str


@dataclass(slots=True)
class _SectionBlock:
    section: str
    lines: list[_IndexedLine]


def _clean_heading(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def _build_section_blocks(pages: Sequence[PageText]) -> list[_SectionBlock]:
    """Group page lines into article/section blocks while tracking 1-based page provenance."""
    blocks: list[_SectionBlock] = []
    current_section: str | None = None
    current_lines: list[_IndexedLine] = []
    pending_group_headers: list[_IndexedLine] = []

    def flush_current() -> None:
        nonlocal current_section, current_lines
        if current_lines and any(item.text.strip() for item in current_lines):
            blocks.append(
                _SectionBlock(
                    section=current_section or "Preámbulo",
                    lines=list(current_lines),
                )
            )
        current_lines = []

    for page_obj in pages:
        for raw_line in page_obj.text.split("\n"):
            stripped = raw_line.strip()
            if _FOOTER_RE.match(stripped):
                continue

            if stripped and _GROUP_HEADING_RE.match(stripped):
                pending_group_headers.append(_IndexedLine(page=page_obj.page, text=stripped))
                continue

            if stripped and _SECTION_HEADING_RE.match(stripped):
                flush_current()
                current_section = _clean_heading(stripped)
                current_lines = [*pending_group_headers, _IndexedLine(page=page_obj.page, text=stripped)]
                pending_group_headers = []
                continue

            if pending_group_headers and stripped:
                # Group header followed by prose rather than an Artículo: attach to current or new block
                if current_section is None:
                    current_section = _clean_heading(pending_group_headers[-1].text)
                current_lines.extend(pending_group_headers)
                pending_group_headers = []

            if stripped or current_lines:
                current_lines.append(_IndexedLine(page=page_obj.page, text=stripped))

    if pending_group_headers:
        current_lines.extend(pending_group_headers)
    flush_current()
    return blocks


def _trim_lines(lines: list[_IndexedLine]) -> list[_IndexedLine]:
    start = 0
    end = len(lines)
    while start < end and not lines[start].text.strip():
        start += 1
    while end > start and not lines[end - 1].text.strip():
        end -= 1
    return lines[start:end]


def _render_lines(lines: Sequence[_IndexedLine]) -> str:
    rendered: list[str] = []
    prev_blank = False
    for item in lines:
        if not item.text.strip():
            if not prev_blank:
                rendered.append("")
            prev_blank = True
        else:
            rendered.append(item.text)
            prev_blank = False
    return "\n".join(rendered).strip()


def _split_long_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split an oversized text string on sentence/word boundaries with controlled overlap."""
    if len(text) <= max_chars:
        return [text]

    parts: list[str] = []
    start = 0
    text_len = len(text)
    effective_overlap = min(overlap_chars, max_chars // 3)

    while start < text_len:
        end = min(start + max_chars, text_len)
        if end < text_len:
            # Prefer breaking at paragraph, newline, sentence punctuation, or space
            candidate = text[start:end]
            split_pos = -1
            for sep in ("\n\n", "\n", ". ", "; ", ", ", " "):
                idx = candidate.rfind(sep)
                if idx >= max_chars // 2:
                    split_pos = start + idx + len(sep)
                    break
            if split_pos != -1:
                end = split_pos

        piece = text[start:end].strip()
        if piece:
            parts.append(piece)

        if end >= text_len:
            break

        next_start = max(start + 1, end - effective_overlap)
        # Align overlap start to a word boundary when possible
        if next_start > start:
            space_idx = text.find(" ", next_start, end)
            if space_idx != -1 and space_idx < end - 1:
                next_start = space_idx + 1
        start = next_start

    return parts


def _split_block(
    block: _SectionBlock,
    *,
    max_chars: int,
    overlap_chars: int,
) -> list[tuple[int, str, str]]:
    """Split a section block only when it exceeds max_chars, keeping accurate page & section."""
    trimmed = _trim_lines(block.lines)
    if not trimmed:
        return []

    full_text = _render_lines(trimmed)
    if not full_text:
        return []

    first_page = trimmed[0].page
    if len(full_text) <= max_chars:
        return [(first_page, block.section, full_text)]

    # Split along line/paragraph boundaries while preserving starting page per sub-chunk
    sub_chunks: list[tuple[int, str, str]] = []
    buffer: list[_IndexedLine] = []
    buffer_len = 0

    for item in trimmed:
        line_len = len(item.text) + 1
        if buffer and buffer_len + line_len > max_chars:
            chunk_text = _render_lines(buffer)
            if chunk_text:
                sub_chunks.append((buffer[0].page, block.section, chunk_text))

            # Build overlap tail from the end of previous buffer
            overlap_lines: list[_IndexedLine] = []
            overlap_len = 0
            for prev_item in reversed(buffer):
                if not prev_item.text.strip():
                    continue
                if overlap_len + len(prev_item.text) + 1 > overlap_chars and overlap_lines:
                    break
                overlap_lines.append(prev_item)
                overlap_len += len(prev_item.text) + 1
            overlap_lines.reverse()

            buffer = [*overlap_lines, item]
            buffer_len = sum(len(x.text) + 1 for x in buffer)
        else:
            buffer.append(item)
            buffer_len += line_len

    if buffer:
        chunk_text = _render_lines(buffer)
        if chunk_text:
            sub_chunks.append((buffer[0].page, block.section, chunk_text))

    # Fallback if any single line/paragraph itself exceeded max_chars
    final_chunks: list[tuple[int, str, str]] = []
    for page_num, section, text in sub_chunks:
        if len(text) <= max_chars:
            final_chunks.append((page_num, section, text))
        else:
            for piece in _split_long_text(text, max_chars=max_chars, overlap_chars=overlap_chars):
                final_chunks.append((page_num, section, piece))

    return final_chunks


def chunk_municipal_pages(
    pages: Sequence[PageText],
    *,
    max_chars: int = 1400,
    overlap_chars: int = 180,
) -> list[ChunkDraft]:
    """Segment extracted PDF pages into article/section-aware chunks with provenance."""
    if max_chars < 100:
        raise ValueError(f"max_chars must be >= 100, got {max_chars}")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError(f"overlap_chars ({overlap_chars}) must be in [0, max_chars).")

    blocks = _build_section_blocks(pages)
    drafts: list[ChunkDraft] = []
    chunk_idx = 0

    for block in blocks:
        for page_num, section, content in _split_block(
            block,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        ):
            drafts.append(
                ChunkDraft(
                    chunk_index=chunk_idx,
                    page=page_num,
                    section=section,
                    content=content,
                )
            )
            chunk_idx += 1

    return drafts
