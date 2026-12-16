"""Unit tests for optional local Voice ASR service (lazy loading, GPU->CPU fallback, hotwords)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from civic_rag.asr import (
    ASRError,
    ASRUnavailableError,
    DisabledASRProvider,
    FasterWhisperASRProvider,
    MockASRProvider,
    create_asr_provider,
    parse_hotwords,
)
from civic_rag.config import Settings


def test_parse_hotwords_deduplicates_trims_and_caps() -> None:
    raw = " vado , IBI,  empadronamiento , VADO , declaración   responsable , , terraza "
    parsed = parse_hotwords(raw, max_terms=4)
    assert parsed == ["vado", "IBI", "empadronamiento", "declaración responsable"]
    assert parse_hotwords(None) == []


def test_disabled_asr_provider_reports_disabled_and_raises_unavailable() -> None:
    provider = DisabledASRProvider()
    assert provider.enabled is False
    ok, detail = provider.check_health()
    assert ok is False
    assert "optional" in detail
    with pytest.raises(ASRUnavailableError):
        provider.transcribe_bytes(b"RIFF....WAVE")


def test_faster_whisper_auto_falls_back_from_gpu_to_cpu_and_passes_hotwords() -> None:
    factory_calls: list[tuple[str, str, str]] = []
    transcribe_kwargs: list[dict[str, object]] = []

    class FakeModel:
        def transcribe(self, _path: str, **kwargs: object) -> tuple[list[object], object]:
            transcribe_kwargs.append(dict(kwargs))
            segments = [SimpleNamespace(text="Quiero pedir un vado permanente"), SimpleNamespace(text="en Zona A")]
            info = SimpleNamespace(language="es", duration=3.2)
            return segments, info

    def fake_factory(model_size: str, *, device: str, compute_type: str) -> object:
        factory_calls.append((model_size, device, compute_type))
        if device == "cuda":
            raise RuntimeError("CUDA driver not available")
        return FakeModel()

    provider = FasterWhisperASRProvider(
        model_size="small",
        language="es",
        device="auto",
        hotwords="vado, ordenanza fiscal, IBI",
        model_factory=fake_factory,
    )
    # Lazy: model factory has NOT been called during __init__
    assert factory_calls == []

    result = provider.transcribe_bytes(b"fake-wav-bytes", filename="consulta.wav")
    assert factory_calls == [("small", "cuda", "float16"), ("small", "cpu", "int8")]
    assert provider.device_used == "cpu"
    assert result.device_used == "cpu"
    assert result.text == "Quiero pedir un vado permanente en Zona A"
    assert result.duration_seconds == 3.2
    assert result.hotwords_applied == ["vado", "ordenanza fiscal", "IBI"]
    assert transcribe_kwargs[0]["hotwords"] == "vado, ordenanza fiscal, IBI"
    assert transcribe_kwargs[0]["language"] == "es"


def test_faster_whisper_falls_back_to_initial_prompt_when_hotwords_kwarg_unsupported() -> None:
    seen: list[dict[str, object]] = []

    class LegacyWhisperModel:
        def transcribe(
            self,
            _path: str,
            *,
            language: str = "es",
            vad_filter: bool = True,
            initial_prompt: str | None = None,
        ) -> tuple[list[object], object]:
            seen.append({"language": language, "initial_prompt": initial_prompt})
            return [SimpleNamespace(text="licencia de obra menor")], SimpleNamespace(
                language="es", duration=1.5
            )

    provider = FasterWhisperASRProvider(
        device="cpu",
        hotwords=["obra menor", "vado"],
        model_factory=lambda *a, **kw: LegacyWhisperModel(),
    )
    res = provider.transcribe_bytes(b"wav-data", filename="clip.wav")
    assert res.text == "licencia de obra menor"
    assert seen[0]["initial_prompt"] == "obra menor, vado"


def test_faster_whisper_rejects_empty_audio() -> None:
    provider = FasterWhisperASRProvider(device="cpu", model_factory=lambda *a, **kw: object())
    with pytest.raises(ASRError):
        provider.transcribe_bytes(b"")


def test_create_asr_provider_factory_respects_enabled_flag() -> None:
    disabled = create_asr_provider(Settings(asr_enabled=False))
    assert isinstance(disabled, DisabledASRProvider)

    enabled = create_asr_provider(Settings(asr_enabled=True, asr_model_size="tiny", asr_device="cpu"))
    assert isinstance(enabled, FasterWhisperASRProvider)
    assert enabled.model_name == "tiny"

    mock_asr = MockASRProvider(transcript="hola", hotwords="vado")
    assert mock_asr.enabled is True
    assert mock_asr.transcribe_bytes(b"abc").text == "hola"
