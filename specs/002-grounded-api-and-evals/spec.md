# Feature Specification: Grounded RAG REST API, Citation Verification, Abstention & Automated Evaluation Suite

**Feature Branch**: `002-grounded-api-and-evals`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Spec 002: FastAPI REST API (/api/health, /api/documents, /api/ingest, /api/query), decoupled LLM provider layer (Ollama default qwen2.5:7b-instruct, OpenAI-compatible remote via .env, deterministic mock for CI), structured JSON grounded generation with post-generation citation validation, mandatory abstention with structured human-in-the-loop escalation drafts, optional lightweight reranker toggle, and automated RAG evaluation suite (evals/golden_dataset.json across 4 categories + python -m evals.run_eval comparing BM25 vs Vector vs Hybrid RRF and measuring Recall@5, MRR, valid citation rate, temporal validity accuracy, and abstention accuracy)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Grounded Citizen Query with Verifiable Citations (Priority: P1)

As a citizen or municipal front-desk clerk, I want to submit a natural-language Spanish question to the REST API and receive a concise answer grounded strictly in active municipal regulations, complete with traceable citations (`[Documento, sección, pág. Y]`) and the underlying retrieved passages with score breakdowns, so that I can trust and verify every normative claim.

**Why this priority**: Grounded, citation-backed answering is the primary end-user value of the assistant and enforces Constitutional Principles I and II.

**Independent Test**: Can be fully tested by calling `POST /api/query` with single-document, multi-document (e.g., vado procedure + 2026 fee), and temporal-validity questions against the indexed corpus (using either the deterministic mock LLM in CI or Ollama `qwen2.5:7b-instruct` locally) and verifying that `grounded=true`, `abstained=false`, every returned citation maps to an actual retrieved active chunk, and no superseded 2025 content appears.

**Acceptance Scenarios**:

1. **Given** the 5 sample municipal PDFs are indexed (with Vados 2025 inactive and Vados 2026 active), **When** a caller posts `"Quiero poner un vado permanente: ¿qué documentos necesito y cuánto cuesta en Zona A?"` to `POST /api/query`, **Then** the response returns `grounded=true`, `abstained=false`, cites both the 2026 Procedures Catalog (`Ficha 1`) and the 2026 Curb-Cut Fee Ordinance (`Artículo 4`, 45,00 €/m lineal/año, never 38,00 € from 2025), and includes the retrieved chunks with `vector_score`, `bm25_score`, and `rrf_score`.
2. **Given** the LLM emits a JSON response containing a `chunk_id` that was NOT in the retrieved candidate set (or emits `abstained=false` with zero valid citations), **When** post-generation citation validation runs, **Then** the system rejects the unverified output, sets `grounded=false` and `abstained=true`, clears invalid citations, and returns a safe abstention message plus a structured `escalation_draft`.
3. **Given** a caller specifies retrieval options (`mode: "hybrid" | "vector" | "bm25"`, `top_k`, `only_active`, or optional `rerank`), **When** `POST /api/query` runs, **Then** retrieval executes with those parameters and reports the exact `retrieval_mode`, `reranked` flag, and full per-chunk score breakdown in the response.

---

### User Story 2 - Mandatory Abstention & Human-in-the-Loop Escalation (Priority: P1)

As a municipal compliance officer, I want the assistant to explicitly abstain whenever a question falls outside the indexed regulations or lacks sufficient supporting evidence—and automatically prepare a structured escalation draft for a human civil servant—so that the system never hallucinates municipal rules, subsidies, or fees.

**Why this priority**: Zero-hallucination abstention with structured human handoff is a non-negotiable safety requirement for public-sector assistants.

**Independent Test**: Can be fully tested by sending out-of-scope trap questions (e.g., `"¿Hay subvención municipal para instalar aerotermia?"` or `"¿Cuánto cuesta el bono de la piscina municipal?"`) to `POST /api/query` and verifying `abstained=true`, `grounded=false`, `citations=[]`, zero fabricated numbers/policies in `answer`, and a complete `escalation_draft` with suggested municipal department, checked sources, and ready-to-send handoff summary.

**Acceptance Scenarios**:

1. **Given** an out-of-scope citizen question whose topic is absent from the corpus (e.g., aerotermia subsidies or municipal pool passes), **When** `POST /api/query` executes, **Then** either the pre-generation evidence gate or the grounded generator abstains (`abstained=true`, `grounded=false`), explains clearly that the indexed municipal regulations do not cover the question, and returns a populated `escalation_draft`.
2. **Given** an answerable question whose generation succeeds with low confidence (`confidence < low_confidence_threshold`), **When** `POST /api/query` returns the response, **Then** an `escalation_draft` is still attached so a citizen or clerk can seamlessly escalate for human verification.
3. **Given** an `escalation_draft` is generated, **When** inspected, **Then** it contains structured fields: `suggested_department`, `citizen_question`, `reason`, `checked_sources`, `draft_message`, and `priority`.

---

### User Story 3 - Document Management, Upload Ingestion & Health REST Endpoints (Priority: P2)

As a municipal maintainer or web UI client, I want REST endpoints to check system health, list indexed documents with validity statuses, and upload new PDF regulations via multipart form data so that the corpus and service health can be managed and inspected cleanly over HTTP.

**Why this priority**: Provides the complete HTTP contract consumed by the Spec 003 Inspector UI and external callers while reusing Spec 001's idempotent, version-aware ingestion service.

**Independent Test**: Can be fully tested via FastAPI's `TestClient` (with injected mock/fake dependencies) covering `GET /api/health`, `GET /api/documents` (all vs `only_active=true`), and `POST /api/ingest` (new PDF ingestion, duplicate upload returning `skipped_duplicate`, empty/non-PDF rejection returning HTTP 400/422).

**Acceptance Scenarios**:

1. **Given** the API server is running, **When** a client requests `GET /api/health`, **Then** it returns HTTP 200 with structured status for PostgreSQL/`pgvector`, embedding provider, and LLM provider (`status: "ok" | "degraded"`, model names, and active/total document counts) without exposing credentials or API keys.
2. **Given** multiple municipal documents are indexed (both active and superseded), **When** a client requests `GET /api/documents`, **Then** it returns all documents with `id`, `title`, `doc_family`, `year`, `vigente`, `source_filename`, `page_count`, `chunk_count`, and `created_at` (and filters to active-only when `?only_active=true`).
3. **Given** a maintainer uploads a valid PDF with `title`, `doc_family`, and `year` to `POST /api/ingest`, **When** the endpoint processes the upload, **Then** it returns the structured `IngestionOutcome` (`ingested` or `skipped_duplicate`, `vigente`, `superseded_document_ids`, `chunk_count`); invalid/empty files return HTTP 400 with a clear error message.

---

### User Story 4 - Automated RAG Evaluation Suite & Retrieval Strategy Comparison (Priority: P1)

As an engineer evaluating RAG quality, I want a curated golden evaluation dataset covering all 4 municipal evaluation categories and an automated evaluation runner that compares `bm25`, `vector`, and `hybrid` (RRF) retrieval—plus end-to-end grounded generation—and outputs reproducible Markdown and JSON reports so that every reported metric in the portfolio is empirically measured.

**Why this priority**: Objective, reproducible measurement of `Recall@5`, `MRR`, citation validity, temporal validity, and abstention accuracy is essential to prove the architecture works beyond anecdotal demos.

**Independent Test**: Can be fully tested in two ways: (1) offline unit tests verifying metric calculations (`Recall@K`, `MRR`, citation validity, temporal validity, abstention accuracy) and golden dataset schema integrity without external services, and (2) running `python -m evals.run_eval` against real Docker PostgreSQL + Ollama (`bge-m3` + `qwen2.5:7b-instruct`) to produce real Markdown/JSON reports.

**Acceptance Scenarios**:

1. **Given** `evals/golden_dataset.json`, **When** validated, **Then** it contains 24 Spanish municipal evaluation cases split evenly across 4 categories: `direct` (6), `multi_doc` (6), `temporal_validity` (6), and `abstention` (6), each specifying expected source document families/sections, required or forbidden factual signals (e.g., 2026 tariffs required, 2025 tariffs forbidden), and `should_abstain`.
2. **Given** the indexed sample corpus, **When** `python -m evals.run_eval` executes, **Then** it evaluates `bm25`, `vector`, and `hybrid` retrieval modes across all answerable cases and reports comparative **Recall@5** and **MRR** side by side (with an optional flag to compare reranking enabled vs disabled).
3. **Given** full end-to-end evaluation mode runs against the grounded query pipeline, **When** `python -m evals.run_eval` completes, **Then** it reports **Valid Citation Rate**, **Temporal Validity Accuracy** (0% 2025 leakage), **Abstention Accuracy** on trap questions, and **False Abstention Rate** on answerable questions, writing structured reports to `evals/results/latest_report.json` and `evals/results/latest_report.md`.

---

### Edge Cases

- **Malformed or non-JSON LLM output**: If the LLM wraps JSON in markdown code fences or produces invalid JSON, the parser MUST attempt safe JSON extraction once; if still unparseable, the service MUST fail safely into abstention (`abstained=true`, `grounded=false`, `escalation_draft` populated) rather than returning raw ungrounded prose or crashing with HTTP 500.
- **Fabricated or hallucinated chunk IDs**: If the LLM cites `[9999]` or any chunk ID not present in the retrieved candidate list, post-generation validation MUST strip/reject the response and abstain cleanly.
- **Partial retrieval on trap queries**: Out-of-scope queries (e.g., "subvención aerotermia") may still return top-5 vector neighbors with low similarity scores; the evidence gate + strict grounding prompt MUST ensure the system abstains rather than stretching unrelated chunks into an answer.
- **LLM provider unreachable or timeout**: `POST /api/query` MUST return a clean HTTP 503 with structured diagnostic detail (never leaking API keys or raw stack traces), while `GET /api/health` reports `degraded` rather than crashing.
- **Non-PDF or oversized upload to `POST /api/ingest`**: Non-PDF files, empty uploads, or scanned PDFs with no extractable text MUST be rejected with HTTP 400 and an actionable message.
- **Optional reranker disabled vs enabled**: When `RERANKER_MODE=none` (default), `reranked=false` and `rerank_score=None`; when `RERANKER_MODE=heuristic` (or `rerank=true`), reranking re-orders retrieved candidates deterministically and populates `rerank_score` without requiring PyTorch or heavy ML dependencies.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST provide a decoupled `LLMProvider` protocol supporting: (a) local zero-cost Ollama chat completions (`/api/chat`, default `qwen2.5:7b-instruct`, temperature `0.0`), (b) server-side OpenAI-compatible chat completions via `.env` with bounded retries and exponential backoff, and (c) a deterministic offline mock LLM provider for unit and API tests.
- **FR-002**: System MUST construct a grounded Spanish system/user prompt that enumerates retrieved chunks with explicit numeric chunk IDs and provenance metadata, instructing the LLM to rely exclusively on those chunks and return structured JSON (`answer`, `cited_chunk_ids`, `abstained`, `abstention_reason`, `confidence`).
- **FR-003**: System MUST enforce a pre-generation evidence gate: when retrieval yields zero chunks or the top candidate fails the configured evidence threshold, the service MUST abstain deterministically without invoking speculative generation.
- **FR-004**: System MUST enforce strict post-generation citation validation: every ID in `cited_chunk_ids` MUST exist in the current query's retrieved chunks; any grounded claim with zero valid citations or fabricated chunk IDs MUST be rejected and converted into a safe abstention with an escalation draft.
- **FR-005**: System MUST format verified citations into structured `Citation` objects (`chunk_id`, `document_id`, `title`, `year`, `section`, `page`, `label` such as `[Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026), Artículo 4. Cuota tributaria y tarifas 2026, pág. 2]`) and ensure inline citation traceability in grounded answers.
- **FR-006**: System MUST generate a structured `EscalationDraft` (`suggested_department`, `citizen_question`, `reason`, `checked_sources`, `draft_message`, `priority`) whenever `abstained=true` OR `confidence < low_confidence_threshold`.
- **FR-007**: System MUST provide an optional, toggleable lightweight reranker (`none` | `heuristic` | `llm`) without introducing PyTorch or heavy ML packages into core dependencies, exposing `rerank_score` on returned chunks when active.
- **FR-008**: System MUST expose a FastAPI REST API with:
  - `GET /api/health`
  - `GET /api/documents` (with optional `only_active` query param)
  - `POST /api/ingest` (multipart PDF upload + `title`, `doc_family`, `year`)
  - `POST /api/query` (JSON request returning `answer`, `citations`, `retrieved_chunks`, `grounded`, `abstained`, `confidence`, `abstention_reason`, `escalation_draft`, `retrieval_mode`, `reranked`, `latency_ms`)
- **FR-009**: System MUST NEVER accept or store API keys in HTTP request payloads, query parameters, or browser storage; all remote provider credentials MUST come exclusively from server-side environment variables.
- **FR-010**: System MUST include `evals/golden_dataset.json` containing 24 synthetic Spanish municipal test cases across 4 balanced categories: `direct` (6), `multi_doc` (6), `temporal_validity` (6), and `abstention` (6).
- **FR-011**: System MUST provide an automated evaluation runner (`python -m evals.run_eval`) that compares `bm25`, `vector`, and `hybrid` retrieval strategies (`Recall@5` and `MRR`), evaluates end-to-end grounded generation (`valid_citation_rate`, `temporal_validity_accuracy`, `abstention_accuracy`, `false_abstention_rate`), prints a concise summary table, and writes JSON + Markdown reports under `evals/results/`.
- **FR-012**: System MUST cover citation parsing/validation, abstention rules, escalation draft generation, reranking, evaluation metrics, and all 4 FastAPI endpoints with fast offline `pytest` unit/API tests using deterministic mocks (zero GPU, Docker, or API keys required in CI).

### Key Entities *(include if feature involves data)*

- **Citation**: Verified source reference mapped from a retrieved chunk (`chunk_id`, `document_id`, `title`, `doc_family`, `year`, `section`, `page`, `label`).
- **EscalationDraft**: Structured human-in-the-loop handoff payload (`suggested_department`, `citizen_question`, `reason`, `checked_sources`, `draft_message`, `priority`).
- **QueryRequest / QueryResponse**: API contract for grounded RAG queries, including retrieval controls (`top_k`, `mode`, `only_active`, `rerank`) and full observability outputs (`answer`, `citations`, `retrieved_chunks`, `grounded`, `abstained`, `confidence`, `abstention_reason`, `escalation_draft`, `retrieval_mode`, `reranked`, `latency_ms`).
- **HealthResponse**: Operational status for database (`pgvector`), embedding provider, LLM provider, and document counts.
- **EvalCase / EvalReport**: Golden evaluation case schema (category, question, expected document families/sections, required/forbidden answer signals, `should_abstain`) and aggregated comparison report across retrieval modes and grounding quality metrics.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 4 REST API endpoints (`/api/health`, `/api/documents`, `/api/ingest`, `/api/query`) pass automated contract and error-handling tests via FastAPI `TestClient` with deterministic mocks in under 10 seconds offline.
- **SC-002**: 100% of post-generation validation tests confirm that fabricated chunk IDs, empty citations on non-abstained outputs, or unparseable LLM JSON are safely converted into `abstained=true`, `grounded=false` with a populated `escalation_draft`.
- **SC-003**: Running `python -m evals.run_eval` against the real Docker PostgreSQL + Ollama (`bge-m3` + `qwen2.5:7b-instruct`) stack completes end-to-end over all 24 golden cases and saves reproducible Markdown and JSON reports comparing `bm25`, `vector`, and `hybrid` retrieval.
- **SC-004**: On the real end-to-end evaluation run over the 24 golden cases:
  - **Abstention Accuracy** on out-of-scope trap cases reaches **100%** (0% hallucination on all 6 trap questions).
  - **Temporal Validity Accuracy** on 2025 vs 2026 cases reaches **100%** (zero leakage of repealed 2025 tariffs).
  - **Valid Citation Rate** on grounded answers reaches **100%** (every emitted citation corresponds to a real retrieved active chunk).
  - **Hybrid RRF** matches or outperforms standalone single-leg retrieval on `Recall@5` and `MRR`.
- **SC-005**: `ruff check .` passes with zero errors and the full offline `pytest -m "not integration"` suite passes in CI without Docker, Ollama, or API keys.

## Assumptions

- Local LLM generation defaults to Ollama `qwen2.5:7b-instruct` (already pulled on the local machine) at `temperature = 0.0` for maximum determinism and strict JSON adherence.
- Evaluation report outputs under `evals/results/` are generated dynamically by running `python -m evals.run_eval` (no hand-crafted or hardcoded metrics).
- Voice ASR (`POST /api/query/voice`) and the web Inspector UI (`GET /`) are explicitly deferred to Spec `003-voice-asr-and-inspector-ui`.
