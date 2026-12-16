# Implementation Plan: Optional Local Voice ASR & Technical RAG Inspector UI

**Branch**: `003-voice-asr-and-inspector-ui` | **Date**: 2026-12-16 | **Spec**: [spec.md](file:///d:/DevStuff/civic-rag-assistant/specs/003-voice-asr-and-inspector-ui/spec.md)

**Input**: Feature specification from `/specs/003-voice-asr-and-inspector-ui/spec.md`

## Summary

Add an optional, lazy-loaded local speech-to-text module (`src/civic_rag/asr/`) powered by `faster-whisper` (with automatic GPU-to-CPU fallback and short municipal hotwords biasing), wire `POST /api/query/voice` and ASR health reporting into FastAPI, and serve a lightweight, zero-build HTML/CSS/JS Technical RAG Inspector UI directly from FastAPI at `GET /` (with static assets under `/static/`).

## Technical Context

**Language/Version**: Python 3.12+ (`uv`), modern vanilla HTML5 / CSS3 / ES2023 (zero Node build step)

**Primary Dependencies**: Existing FastAPI + Pydantic v2 stack; optional extra `[voice]` (`faster-whisper>=1.1.0`) strictly lazy-imported inside `FasterWhisperASRProvider`

**Testing**: Offline `pytest` unit & FastAPI `TestClient` tests (no `faster-whisper` or GPU needed in CI), `ruff check`, plus live browser verification against local FastAPI + Docker PostgreSQL + Ollama

**Constraints**: Zero mandatory ML/audio packages in core; zero browser API key inputs; XSS-safe DOM updates (`textContent` everywhere); clean keyboard accessibility and responsive layout

## Constitution Check

*GATE: Passed before implementation.*

- **I. Groundedness & Mandatory Abstention**: `POST /api/query/voice` routes every transcript through the exact same `GroundedRAGService.query(...)` pipeline; the UI highlights `Grounded` vs `Abstained — Escalado a funcionario` badges and presents the full Human-in-the-Loop Escalation Card.
- **II. Verifiable Inline Citations**: UI renders verifiable citation chips (`[Documento, sección, pág. Y]`) resolved exclusively from validated API citations.
- **III. Transparent, Framework-Free RAG Core**: UI is specifically designed as a Technical RAG Inspector exposing per-chunk `RRF`, `Vector (#rank)`, `BM25 (#rank)`, and optional `Rerank` scores alongside `vigente` / `DEROGADA` badges.
- **IV. Local-First, Zero-Cost & Server-Side Credentials**: Local `faster-whisper` runs offline at zero cost with GPU-to-CPU fallback; zero API key input fields exist anywhere in the UI.
- **V. Regulatory Validity Control & Idempotent Ingestion**: UI includes a live Indexed Corpus panel showing `Vigente` vs `Derogada` documents and an optional PDF upload form backed by `POST /api/ingest`.
- **VI. Synthetic Public Corpus Only**: All 4 showcase query presets and UI copy reference the synthetic "Ayuntamiento de Ejemplo" corpus.
- **VII. Verifiable Evaluation & Reproducible CI**: ASR lazy-loading, GPU→CPU fallback, hotwords parsing, `POST /api/query/voice`, and UI routes are tested offline with mocks in `pytest` and `ruff`.

## Project Structure

```text
specs/003-voice-asr-and-inspector-ui/
├── spec.md
├── plan.md
├── tasks.md
└── checklists/
    └── requirements.md

src/civic_rag/
├── config.py                        # Add asr_enabled, asr_model_size, asr_language, asr_device, asr_hotwords
├── models.py                        # Add TranscriptionResult, VoiceQueryResponse, optional asr on HealthResponse
├── asr/
│   ├── __init__.py
│   ├── base.py                      # ASRProvider protocol, ASRError, ASRUnavailableError, parse_hotwords
│   ├── whisper.py                   # FasterWhisperASRProvider (lazy import, GPU->CPU fallback, hotwords biasing)
│   ├── mock.py                      # DisabledASRProvider & MockASRProvider
│   └── factory.py                   # create_asr_provider(settings)
├── api/
│   ├── dependencies.py              # Wire asr_provider into AppContainer
│   └── app.py                       # Add POST /api/query/voice, asr in /api/health, GET / + /static mount
└── web/
    ├── __init__.py
    ├── index.html                   # Technical RAG Inspector UI (Spanish)
    └── static/
        ├── styles.css               # Modern accessible CSS (color-scheme, details styling, responsive grid)
        └── app.js                   # Clean vanilla ES module client (safe textContent rendering, 4 presets, voice upload, corpus panel)

tests/unit/
├── test_asr.py                      # Hotwords parsing, lazy import guard, GPU->CPU fallback, Disabled/Mock providers
└── test_voice_and_ui_api.py         # POST /api/query/voice (mock ok, disabled 503, bad format 400, silent 400), GET / & /static/*
```

## Key Design Decisions

1. **Lazy-Loaded `faster-whisper` with GPU→CPU Fallback**:
   - `FasterWhisperASRProvider` only imports `faster_whisper` inside `_load_model()` on first transcription (or availability probe via `importlib.util.find_spec("faster_whisper")`).
   - When `device="auto"`, it first tries `WhisperModel(size, device="cuda", compute_type="float16")` and upon any `RuntimeError`/`OSError`/`ValueError` transparently retries `WhisperModel(size, device="cpu", compute_type="int8")`, recording `device_used`.
   - Passes the curated municipal hotwords string to `model.transcribe(..., language=lang, hotwords=hotwords_str, vad_filter=True)` with graceful fallback if a version does not accept `hotwords` (falling back to `initial_prompt`).
2. **Zero-Build Technical RAG Inspector UI**:
   - Served via `GET /` (`FileResponse`) and `/static` (`StaticFiles`) from `src/civic_rag/web/`.
   - Strict XSS prevention: all API-supplied strings (`answer`, `citations`, `retrieved_chunks`, `escalation_draft`, `documents`, `transcription`) are rendered via DOM node creation + `textContent` (never raw `innerHTML` interpolation).
   - Native `<details>` / `<summary>` accordions for chunk inspection and corpus PDF upload, accessible `aria-live="polite"` status feedback, and `color-scheme: light dark` support with crisp municipal slate/emerald/amber palette.

## Complexity Tracking

No constitution violations; zero frontend build tools or mandatory ML dependencies introduced.
