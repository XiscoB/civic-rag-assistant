"""Base ASR provider protocol, errors, and municipal hotwords helper."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from civic_rag.models import TranscriptionResult


class ASRError(RuntimeError):
    """Raised when local speech-to-text transcription fails."""


class ASRUnavailableError(ASRError):
    """Raised when optional voice ASR is disabled or `[voice]` dependencies are missing."""


class ASRProvider(Protocol):
    """Clean protocol for optional local voice transcription."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def enabled(self) -> bool: ...

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.wav",
    ) -> TranscriptionResult: ...

    def check_health(self) -> tuple[bool, str]: ...


def parse_hotwords(raw: str | Sequence[str] | None, *, max_terms: int = 20) -> list[str]:
    """Normalize a short comma-separated or list-based municipal hotwords collection."""
    if raw is None:
        return []
    items = raw.split(",") if isinstance(raw, str) else list(raw)
    cleaned: list[str] = []
    seen: set[str] = set()
    for term in items:
        normalized = " ".join(str(term).strip().split())
        if not normalized:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(normalized)
        if len(cleaned) >= max_terms:
            break
    return cleaned
