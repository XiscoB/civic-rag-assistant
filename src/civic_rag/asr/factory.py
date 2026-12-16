"""Factory helper for optional local ASR provider."""

from __future__ import annotations

from civic_rag.asr.base import ASRProvider
from civic_rag.asr.mock import DisabledASRProvider
from civic_rag.asr.whisper import FasterWhisperASRProvider
from civic_rag.config import Settings


def create_asr_provider(settings: Settings) -> ASRProvider:
    """Return DisabledASRProvider by default or FasterWhisperASRProvider when ASR_ENABLED=true."""
    if not settings.asr_enabled:
        return DisabledASRProvider()
    return FasterWhisperASRProvider(
        model_size=settings.asr_model_size,
        language=settings.asr_language,
        device=settings.asr_device,
        hotwords=settings.asr_hotwords,
    )
