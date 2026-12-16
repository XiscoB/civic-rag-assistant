"""Optional local speech-to-text (ASR) layer with lazy faster-whisper loading."""

from civic_rag.asr.base import ASRError, ASRProvider, ASRUnavailableError, parse_hotwords
from civic_rag.asr.factory import create_asr_provider
from civic_rag.asr.mock import DisabledASRProvider, MockASRProvider
from civic_rag.asr.whisper import FasterWhisperASRProvider

__all__ = [
    "ASRError",
    "ASRProvider",
    "ASRUnavailableError",
    "DisabledASRProvider",
    "FasterWhisperASRProvider",
    "MockASRProvider",
    "create_asr_provider",
    "parse_hotwords",
]
