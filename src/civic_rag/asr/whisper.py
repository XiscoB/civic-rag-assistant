"""Lazy-loaded local faster-whisper ASR provider with GPU->CPU fallback and municipal hotwords."""

from __future__ import annotations

import importlib
import importlib.util
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from civic_rag.asr.base import ASRError, ASRUnavailableError, parse_hotwords
from civic_rag.models import TranscriptionResult


def _default_import_whisper_model() -> Any:
    """Lazily import `WhisperModel` only when voice ASR is actually invoked."""
    try:
        module = importlib.import_module("faster_whisper")
    except ImportError as exc:
        raise ASRUnavailableError(
            "Optional package `faster-whisper` is not installed. "
            "Install it with `uv sync --extra voice`."
        ) from exc
    return module.WhisperModel


class FasterWhisperASRProvider:
    """Local speech-to-text using `faster-whisper` with automatic GPU->CPU fallback.

    Context biasing uses a short curated list of municipal hotwords passed via
    `hotwords` (with fallback to `initial_prompt` for older faster-whisper builds).
    """

    def __init__(
        self,
        *,
        model_size: str = "small",
        language: str = "es",
        device: Literal["auto", "cuda", "cpu"] = "auto",
        hotwords: str | list[str] | None = None,
        model_factory: Callable[..., Any] | None = None,
    ) -> None:
        self._model_size = model_size
        self._language = language
        self._requested_device = device
        self._hotwords = parse_hotwords(hotwords)
        self._model_factory = model_factory
        self._model: Any = None
        self._device_used: str = "cpu" if device == "cpu" else device

    @property
    def provider_name(self) -> str:
        return "faster-whisper"

    @property
    def model_name(self) -> str:
        return self._model_size

    @property
    def enabled(self) -> bool:
        return True

    @property
    def hotwords(self) -> list[str]:
        return list(self._hotwords)

    @property
    def device_used(self) -> str:
        return self._device_used

    def _get_factory(self) -> Callable[..., Any]:
        if self._model_factory is not None:
            return self._model_factory
        return _default_import_whisper_model()

    def _ensure_model_loaded(self) -> Any:
        if self._model is not None:
            return self._model

        factory = self._get_factory()
        if self._requested_device == "cpu":
            self._model = factory(self._model_size, device="cpu", compute_type="int8")
            self._device_used = "cpu"
            return self._model

        if self._requested_device == "cuda":
            self._model = factory(self._model_size, device="cuda", compute_type="float16")
            self._device_used = "cuda"
            return self._model

        # Automatic GPU -> CPU fallback
        try:
            self._model = factory(self._model_size, device="cuda", compute_type="float16")
            self._device_used = "cuda"
            return self._model
        except Exception:
            self._model = factory(self._model_size, device="cpu", compute_type="int8")
            self._device_used = "cpu"
            return self._model

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.wav",
    ) -> TranscriptionResult:
        if not audio_bytes:
            raise ASRError("Uploaded audio payload is empty.")

        model = self._ensure_model_loaded()
        suffix = Path(filename).suffix.lower() or ".wav"
        hotwords_str = ", ".join(self._hotwords) if self._hotwords else None

        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(audio_bytes)
            tmp.flush()

            try:
                kwargs: dict[str, Any] = {
                    "language": self._language,
                    "vad_filter": True,
                }
                if hotwords_str:
                    kwargs["hotwords"] = hotwords_str

                try:
                    segments, info = model.transcribe(tmp.name, **kwargs)
                except TypeError:
                    # Fallback for older faster-whisper builds lacking `hotwords` kwarg
                    kwargs.pop("hotwords", None)
                    if hotwords_str:
                        kwargs["initial_prompt"] = hotwords_str
                    segments, info = model.transcribe(tmp.name, **kwargs)

                transcript = " ".join(
                    str(getattr(seg, "text", "")).strip() for seg in segments
                ).strip()
            except ASRUnavailableError:
                raise
            except Exception as exc:
                raise ASRError(f"Local ASR transcription failed: {exc}") from exc

        duration = float(getattr(info, "duration", 0.0) or 0.0)
        detected_lang = str(getattr(info, "language", self._language) or self._language)
        return TranscriptionResult(
            text=transcript,
            language=detected_lang,
            duration_seconds=round(max(0.0, duration), 2),
            device_used=self._device_used,
            hotwords_applied=list(self._hotwords),
        )

    def check_health(self) -> tuple[bool, str]:
        if self._model is not None:
            return True, f"loaded on {self._device_used}"
        if self._model_factory is not None:
            return True, f"configured ({self._requested_device})"
        installed = importlib.util.find_spec("faster_whisper") is not None
        if not installed:
            return False, "faster-whisper not installed (run `uv sync --extra voice`)"
        return True, f"ready (lazy load, device={self._requested_device})"
