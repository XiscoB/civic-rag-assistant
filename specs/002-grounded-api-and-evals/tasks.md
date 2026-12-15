# Tasks: Grounded RAG REST API, Citation Verification, Abstention & Automated Evaluation Suite

**Input**: Design documents from `/specs/002-grounded-api-and-evals/`
**Prerequisites**: `plan.md`, `spec.md`

## Phase 1: Models & Configuration Extensions

- [x] T001 Extend `src/civic_rag/config.py` and `.env.example` with optional `llm_temperature: float | None`, `min_evidence_vector_score`, and `reranker_mode`
- [x] T002 Extend `src/civic_rag/models.py` with `rerank_score` on `RetrievalResult`, plus `Citation`, `EscalationDraft`, `QueryRequest`, `QueryResponse`, `HealthResponse`, and `ProviderHealth`

## Phase 2: Decoupled LLM Providers & Optional Reranker

- [x] T003 [P] Implement `LLMProvider` protocol, `LLMError`, and defensive JSON extractor in `src/civic_rag/llm/base.py`
- [x] T004 [P] Implement `OllamaLLMProvider` (`src/civic_rag/llm/ollama.py`), `OpenAICompatLLMProvider` with adaptive HTTP 400 `temperature`/`response_format` omission and exponential backoff (`src/civic_rag/llm/openai_compat.py`), `DeterministicMockLLMProvider` (`src/civic_rag/llm/mock.py`), and `create_llm_provider` (`src/civic_rag/llm/factory.py`)
- [x] T005 [P] Implement optional lightweight reranker (`none` | `heuristic` | `llm`) in `src/civic_rag/retrieval/reranker.py`

## Phase 3: Grounded Generation, Citation Verification & Escalation (US1 & US2)

- [x] T006 [P] Implement grounded Spanish prompt builder in `src/civic_rag/generation/prompts.py`
- [x] T007 [P] Implement strict post-generation citation validator and label formatter in `src/civic_rag/generation/citations.py`
- [x] T008 [P] Implement structured human-in-the-loop `EscalationDraft` builder and municipal department router in `src/civic_rag/generation/escalation.py`
- [x] T009 Implement `GroundedRAGService` orchestrator in `src/civic_rag/generation/service.py` (retrieve -> optional rerank -> evidence gate -> generate -> validate -> escalate)

## Phase 4: FastAPI REST API (US3)

- [x] T010 Implement `AppContainer` dependency management in `src/civic_rag/api/dependencies.py`
- [x] T011 Implement FastAPI application and endpoints (`GET /api/health`, `GET /api/documents`, `POST /api/ingest`, `POST /api/query`) in `src/civic_rag/api/app.py`

## Phase 5: Automated RAG Evaluation Suite (US4)

- [x] T012 [P] Author `evals/golden_dataset.json` with 24 balanced Spanish municipal cases (6 `direct`, 6 `multi_doc`, 6 `temporal_validity`, 6 `abstention`)
- [x] T013 [P] Implement evaluation metric calculators in `evals/metrics.py` (`Recall@K`, `MRR`, valid citation rate, temporal validity accuracy, abstention accuracy, false abstention rate)
- [x] T014 Implement `evals/run_eval.py` comparing `bm25`, `vector`, and `hybrid` (+ optional rerank) and generating `evals/results/latest_report.json` and `evals/results/latest_report.md`

## Phase 6: Automated Tests & Real Ollama End-to-End Evaluation

- [x] T015 [P] Write offline unit & API tests in `tests/unit/test_llm_providers.py`, `tests/unit/test_reranker.py`, `tests/unit/test_grounded_generation.py`, `tests/unit/test_eval_metrics.py`, and `tests/unit/test_api.py`
- [x] T016 Run `uv run ruff check .` and `uv run pytest -v` (all unit + API + Postgres integration tests)
- [x] T017 Run real `uv run python -m evals.run_eval` against Docker PostgreSQL (`pgvector`) + Ollama (`bge-m3` + `qwen2.5:7b-instruct`), verify real metrics, and commit clean atomic history
