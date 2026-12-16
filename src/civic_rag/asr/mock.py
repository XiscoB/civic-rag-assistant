"""Disabled default and deterministic mock ASR providers for zero-bloat core and CI."""

from __future__ import annotations

from civic_rag.asr.base import ASRUnavailableError, parse_hotwords
from civic_rag.models import TranscriptionResult


class DisabledASRProvider:
    """Default no-op ASR provider used when `ASR_ENABLED=false`."""

    def __init__(self, *, reason: str = "disabled (optional [voice] extra)") -> None:
        self._reason = reason

    @property
    def provider_name(self) -> str:
        return "disabled"

    @property
    def model_name(self) -> str:
        return "none"

    @property
    def enabled(self) -> bool:
        return False

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.wav",
    ) -> TranscriptionResult:
        raise ASRUnavailableError(
            "Voice ASR is disabled. Install the optional extra with `uv sync --extra voice` "
            "and set `ASR_ENABLED=true` in `.env`."
        )

    def check_health(self) -> tuple[bool, str]:
        return False, self._reason


class MockASRProvider:
    """Deterministic offline ASR provider for unit and FastAPI voice endpoint tests."""

    def __init__(
        self,
        *,
        transcript: str = "¿Cuánto cuesta el vado permanente en Zona A?",
        language: str = "es",
        duration_seconds: float = 2.4,
        device_used: str = "cpu",
        hotwords: str | list[str] | None = None,
    ) -> None:
        self._transcript = transcript
        self._language = language
        self._duration = duration_seconds
        self._device = device_used
        self._hotwords = parse_hotwords(hotwords)

    @property
    def provider_name(self) -> str:
        return "mock_asr"

    @property
    def model_name(self) -> str:
        return "deterministic-mock-asr"

    @property
    def enabled(self) -> bool:
        return True

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.wav",
    ) -> TranscriptionResult:
        return TranscriptionResult(
            text=self._transcript,
            language=self._language,
            duration_seconds=self._duration,
            device_used=self._device,
            hotwords_applied=list(self._hotwords),
        )

    def check_health(self) -> tuple[bool, str]:
        return True, "deterministic mock ASR active"
