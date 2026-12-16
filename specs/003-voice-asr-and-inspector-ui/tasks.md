# Tasks: Optional Local Voice ASR & Technical RAG Inspector UI

**Input**: Design documents from `/specs/003-voice-asr-and-inspector-ui/`
**Prerequisites**: `plan.md`, `spec.md`

## Phase 1: Configuration & Domain Models

- [x] T001 Extend `src/civic_rag/config.py` with `asr_enabled`, `asr_model_size`, `asr_language`, `asr_device`, and `asr_hotwords` settings
- [x] T002 Extend `src/civic_rag/models.py` with `TranscriptionResult`, `VoiceQueryResponse`, and `asr: ProviderHealth | None` on `HealthResponse`

## Phase 2: Optional Local Voice ASR Service (US3)

- [x] T003 [P] Implement `ASRProvider` protocol, `ASRError`, `ASRUnavailableError`, and `parse_hotwords()` in `src/civic_rag/asr/base.py`
- [x] T004 [P] Implement `DisabledASRProvider` and `MockASRProvider` in `src/civic_rag/asr/mock.py`
- [x] T005 Implement `FasterWhisperASRProvider` with lazy `faster_whisper` import, automatic GPU→CPU fallback, and municipal hotwords context biasing in `src/civic_rag/asr/whisper.py`
- [x] T006 Implement `create_asr_provider(settings)` in `src/civic_rag/asr/factory.py` and package exports in `src/civic_rag/asr/__init__.py`

## Phase 3: FastAPI Voice Endpoint & Static UI Wiring (US1, US2, US3)

- [x] T007 Wire `asr_provider` into `AppContainer` and `build_default_container()` in `src/civic_rag/api/dependencies.py`
- [x] T008 Add `POST /api/query/voice`, `asr` health field on `GET /api/health`, and `GET /` + `/static` mount in `src/civic_rag/api/app.py`

## Phase 4: Technical RAG Inspector Web UI (US1 & US2)

- [x] T009 [P] Create semantic accessible HTML structure in `src/civic_rag/web/index.html` (health bar, 4 showcase buttons, retrieval controls, optional voice upload, grounded/abstained panel, escalation card, chunk score accordion, indexed corpus panel + optional PDF ingest drawer)
- [x] T010 [P] Create modern responsive stylesheet in `src/civic_rag/web/static/styles.css`
- [x] T011 Implement safe vanilla ES module client in `src/civic_rag/web/static/app.js` using `textContent` rendering, live health/documents refresh, copyable escalation draft, and optional voice submission

## Phase 5: Automated Testing & Live Browser Verification

- [x] T012 [P] Write offline unit tests for ASR in `tests/unit/test_asr.py` (hotwords, lazy import guard, GPU→CPU fallback, disabled/mock providers)
- [x] T013 [P] Write FastAPI `TestClient` tests in `tests/unit/test_voice_and_ui_api.py` (`POST /api/query/voice` enabled/disabled/bad-format/silent, `GET /`, `/static/*`, `/api/health` with `asr`)
- [x] T014 Run `uv run ruff check .` and `uv run pytest -v`, verify live UI at `http://127.0.0.1:8000/` against real Docker Postgres + Ollama (both grounded multi-doc and abstention + escalation flows), and commit atomic Spec 003 history
