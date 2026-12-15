# Feature Specification: Optional Local Voice ASR & Technical RAG Inspector UI

**Feature Branch**: `003-voice-asr-and-inspector-ui`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Spec 003: Optional local voice/ASR service (asr/) powered by faster-whisper with lazy loading, automatic GPU-to-CPU fallback, short configurable municipal hotwords list, and POST /api/query/voice endpoint (.wav/.ogg/.mp3/.webm/.m4a -> transcribe -> grounded RAG response); plus a lightweight modern HTML/CSS/JS Technical RAG Inspector UI served directly by FastAPI at GET / featuring 4 one-click showcase queries, optional audio upload when ASR is active, grounded vs abstained status badges, verified citations, human-in-the-loop escalation card with copy button, expandable retrieved chunks accordion with BM25/Vector/RRF/Rerank score breakdown, and indexed document validity view (vigente vs derogada)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Technical RAG Inspector Web UI (Priority: P1)

As a municipal reviewer, citizen, or technical evaluator, I want a fast, clean web interface served directly by the backend at `GET /` so that I can run queries (or pick from 4 curated showcase examples), inspect whether the assistant grounded its answer or abstained, view verifiable inline citations, copy the human-in-the-loop escalation draft, and expand the retrieved chunks with exact `BM25`, `Vector`, `RRF`, and optional `Rerank` scores.

**Why this priority**: Makes the core engineering qualities of the RAG pipeline—validity filtering, hybrid RRF transparency, citation grounding, and zero-hallucination abstention—immediately visible and interactive without any frontend build step.

**Independent Test**: Can be fully tested by starting the FastAPI server (or via `TestClient` + live browser verification), loading `GET /`, clicking each of the 4 showcase buttons (multi-doc vado, Saturday minor works, 2026 validity, and aerotermia abstention trap), and confirming the UI renders the appropriate status badges, citations, escalation card on abstention, and expandable chunk score breakdown.

**Acceptance Scenarios**:

1. **Given** the FastAPI application is running, **When** a user opens `GET /`, **Then** the Technical RAG Inspector loads cleanly with zero Node build step, displays live backend health indicators (`PostgreSQL + pgvector`, embeddings model, LLM model, optional ASR status), and never displays any browser-side API key input field.
2. **Given** the user clicks the **Vado multi-doc** showcase button (or submits a custom question), **When** the query completes, **Then** the UI renders a **`Grounded`** badge, confidence and latency metrics, the formatted answer, clickable/highlighted citation pills (`[Documento, sección, pág. Y]`), and an expandable accordion listing every retrieved chunk with its `RRF`, `Vector`, `BM25`, and optional `Rerank` scores plus provenance (`vigente` / `year` / `page` / `section`).
3. **Given** the user clicks the **Pregunta trampa (Abstención)** button (`"¿Hay alguna subvención municipal en 2026 para instalar aerotermia..."`), **When** the query completes, **Then** the UI renders an **`Abstained — Escalado a funcionario`** badge, zero citations, and a prominent **Human-in-the-Loop Escalation Card** showing the suggested municipal department, reason, checked sources, and a working one-click copy button for the escalation draft.
4. **Given** the user adjusts retrieval controls (switching `hybrid` / `vector` / `bm25`, toggling `only_active` to inspect historical 2025 ordinances, or toggling the lightweight heuristic reranker), **When** they re-run a query, **Then** the request reflects those exact parameters and updates the displayed badges and chunk score breakdown accordingly.

---

### User Story 2 - Indexed Municipal Corpus & Validity View (Priority: P2)

As a municipal maintainer or reviewer, I want a clean corpus panel inside the Inspector UI listing all indexed documents with their active (`Vigente`) vs superseded (`Derogada`) status, edition year, page count, and chunk count so that I can verify regulatory version control at a glance.

**Why this priority**: Visually proves that `ordenanza_fiscal_vados_2025.pdf` is stored as superseded (`Derogada`) while `ordenanza_fiscal_vados_2026.pdf` and the other 2026 documents are active (`Vigente`), reinforcing Constitutional Principle V.

**Independent Test**: Can be fully tested by opening the Documents view in the UI and verifying all 5 sample documents appear with accurate `Vigente` (4) vs `Derogada` (1) badges, chunk counts, and live refresh after ingesting a PDF.

**Acceptance Scenarios**:

1. **Given** the 5 sample municipal PDFs are indexed, **When** the user views the indexed corpus panel, **Then** all 5 documents are displayed with title, family, year, page count, chunk count, and clear visual distinction between `Vigente` (4 documents) and `Derogada` (Vados 2025).
2. **Given** the user uploads a PDF via the optional ingestion form in the corpus panel, **When** submitted to `POST /api/ingest`, **Then** the UI reports whether the file was newly ingested or skipped as a SHA-256 duplicate and refreshes the document list automatically.

---

### User Story 3 - Optional Local Voice ASR & `POST /api/query/voice` (Priority: P2)

As a citizen or municipal operator who prefers voice input, I want an optional local speech-to-text module (`asr/`) using `faster-whisper` with municipal domain hotwords and automatic GPU-to-CPU fallback so that uploading a `.wav`, `.ogg`, or `.mp3` audio clip transcribes the question locally and runs it through the exact same grounded RAG pipeline without making ASR a mandatory core dependency.

**Why this priority**: Adds practical multimodal accessibility for municipal desks while keeping the core install lightweight, zero-cost, and 100% green in CI without audio/ML runtimes.

**Independent Test**: Can be fully tested offline via unit and FastAPI `TestClient` tests using a mock `ASRProvider` (verifying audio validation, transcription + grounded RAG orchestration, hotwords forwarding, GPU-to-CPU fallback logic, and graceful HTTP 503 when ASR is disabled or `[voice]` extra is not installed).

**Acceptance Scenarios**:

1. **Given** ASR is disabled (`ASR_ENABLED=false`) or the optional `[voice]` extra is not installed, **When** the core application starts and `GET /api/health` is queried, **Then** the server starts cleanly with zero import errors, reports `status: "ok"` for core RAG services, reports `asr.ok = false` with an informational `"disabled (optional [voice] extra)"` message, and `POST /api/query/voice` returns HTTP 503 with clear installation instructions.
2. **Given** an active `ASRProvider` (either `faster-whisper` when enabled or a mock provider in tests) and a valid `.wav`/`.ogg`/`.mp3` audio upload, **When** `POST /api/query/voice` is called, **Then** the audio is transcribed using the configured Spanish language and municipal hotwords list, passed into `GroundedRAGService.query(...)`, and returns both the structured `transcription` metadata (`text`, `language`, `duration_seconds`, `device_used`, `hotwords_applied`) and the complete grounded `rag` response.
3. **Given** `ASR_DEVICE=auto` on a host without CUDA/cuDNN, **When** `FasterWhisperASRProvider` initializes the model, **Then** it automatically falls back from GPU (`cuda`/`float16`) to CPU (`cpu`/`int8`) and records `device_used = "cpu"` without crashing.
4. **Given** a caller uploads an unsupported file format (e.g., `.txt`), empty audio file, or silent audio that yields an empty transcript, **When** `POST /api/query/voice` executes, **Then** it returns HTTP 400 with a clear Spanish/English diagnostic message.

---

### Edge Cases

- **No `[voice]` package installed in CI or default install**: Importing `civic_rag` or starting `uvicorn civic_rag.api.app:app` MUST NEVER fail with `ModuleNotFoundError: No module named 'faster_whisper'`.
- **Silent or unintelligible audio upload**: If transcription returns blank/whitespace text, `POST /api/query/voice` MUST return HTTP 400 (`"No se pudo transcribir texto del audio."`) instead of executing an empty RAG query.
- **XSS / unsafe text rendering in Inspector UI**: All dynamic content returned by the API (chunk text, document titles, escalation drafts, error messages) MUST be inserted via safe DOM text APIs (`textContent`) rather than unsanitized `innerHTML`.
- **Responsive layout & keyboard accessibility**: The Inspector UI MUST remain cleanly usable on desktop and mobile viewports, support Enter/Ctrl+Enter submission, keyboard-navigable `<details>` accordions, and clear loading/error states without hanging if Ollama takes several seconds.
- **Voice upload UI when ASR is disabled**: The voice upload control MUST gracefully show an informative disabled state (explaining the optional `[voice]` extra) rather than showing broken buttons or cryptic 503 errors.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide an optional `src/civic_rag/asr/` module defining an `ASRProvider` protocol, `TranscriptionResult` model, `DisabledASRProvider`, `MockASRProvider`, and `FasterWhisperASRProvider` using strictly lazy imports of `faster_whisper`.
- **FR-002**: `FasterWhisperASRProvider` MUST support configurable `ASR_ENABLED`, `ASR_MODEL_SIZE`, `ASR_LANGUAGE` (default `"es"`), `ASR_DEVICE` (`"auto" | "cuda" | "cpu"`), and a short curated `ASR_HOTWORDS` list (e.g., `vado, empadronamiento, declaración responsable, IBI, plusvalía, licencia de obra menor, ordenanza fiscal, terraza, sede electrónica`) passed for domain context biasing.
- **FR-003**: `FasterWhisperASRProvider` MUST implement automatic GPU-to-CPU fallback when `ASR_DEVICE="auto"` and CUDA initialization fails or is unavailable, reporting the actual `device_used`.
- **FR-004**: System MUST expose `POST /api/query/voice` accepting multipart audio files (`.wav`, `.ogg`, `.mp3`, `.webm`, `.m4a`) and optional RAG parameters (`top_k`, `mode`, `only_active`, `rerank`), returning `VoiceQueryResponse` (`transcription` + `rag: QueryResponse`), HTTP 503 when ASR is disabled/uninstalled, and HTTP 400 on invalid/empty/silent audio.
- **FR-005**: `GET /api/health` MUST include optional `asr: ProviderHealth` status while keeping overall `status: "ok"` when core services (PostgreSQL/`pgvector`, embeddings, LLM) are healthy and ASR is intentionally disabled.
- **FR-006**: System MUST serve a lightweight, zero-build HTML/CSS/JS Technical RAG Inspector UI directly from FastAPI at `GET /` (with static assets mounted under `/static/`).
- **FR-007**: The Inspector UI MUST provide:
  - Query input box + retrieval configuration controls (`mode`, `only_active`, `rerank`, `top_k`)
  - 4 one-click showcase query buttons (vado multi-doc, Saturday minor works, 2026 validity, and aerotermia abstention trap)
  - Optional voice audio upload integrated with `POST /api/query/voice` (enabled automatically when `/api/health` reports ASR available)
  - Grounded vs Abstained status badges, confidence/latency indicators, formatted answer, and verifiable citation chips
  - Human-in-the-Loop Escalation Card with department, priority, reason, checked sources, and one-click copy action when `escalation_draft` is present
  - Expandable `<details>` accordion showing every retrieved chunk with `RRF`, `Vector`, `BM25`, and optional `Rerank` scores and provenance (`year`, `vigente`/`DEROGADA`, `page`, `section`)
  - Indexed municipal documents panel displaying `Vigente` vs `Derogada` statuses and optional PDF upload form
  - Live system health bar
- **FR-008**: The Inspector UI MUST NEVER include any form field requesting API keys and MUST render all dynamic text safely without XSS vulnerabilities.
- **FR-009**: System MUST cover `ASRProvider` lazy loading, GPU-to-CPU fallback, hotwords normalization, `POST /api/query/voice` (enabled mock, disabled 503, invalid format 400, empty transcript 400), and `GET /` + `/static/*` UI serving with automated offline `pytest` tests.

### Key Entities *(include if feature involves data)*

- **TranscriptionResult**: (`text: str`, `language: str`, `duration_seconds: float`, `device_used: str`, `hotwords_applied: list[str]`)
- **VoiceQueryResponse**: (`transcription: TranscriptionResult`, `rag: QueryResponse`)
- **HealthResponse (extended)**: Adds optional `asr: ProviderHealth` alongside `database_ok`, `pgvector_ok`, `embeddings`, and `llm`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Starting the FastAPI server without `[voice]` installed succeeds with zero import errors and `GET /api/health` returns `status: "ok"` with `asr.ok = false` (informational disabled state).
- **SC-002**: Loading `GET /` in a real browser renders the Technical RAG Inspector cleanly with zero console errors, displays live health and the 5 indexed documents (4 `Vigente`, 1 `Derogada`), and successfully executes both a grounded multi-doc query (showing verified citations + chunk score breakdown) and an abstention trap query (showing the `Abstained` badge + Human-in-the-Loop Escalation Card).
- **SC-003**: 100% of offline unit and API tests for ASR lazy loading, GPU-to-CPU fallback, hotwords parsing, `POST /api/query/voice`, and UI routes pass in CI without `faster-whisper` or GPU, and `ruff check .` passes with zero errors.

## Assumptions

- Core installation (`uv sync`) remains free of `faster-whisper`/PyTorch; voice transcription is opt-in via `uv sync --extra voice` and `ASR_ENABLED=true`.
- UI screenshots for the final portfolio `README.md` (grounded multi-doc case and abstention + escalation case) will be captured cleanly during verification or Spec 004.
- GitHub Actions CI workflow and full portfolio `README.md` are scoped to Spec `004-ci-docs-and-showcase`.
