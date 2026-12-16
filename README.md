# civic-rag-assistant

[![CI](https://github.com/XiscoB/civic-rag-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/XiscoB/civic-rag-assistant/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](pyproject.toml)

A production-grade, **framework-free** municipal Retrieval-Augmented Generation (RAG) assistant built with **Python 3.12**, **FastAPI**, **PostgreSQL 16 + `pgvector`**, and **Ollama**—engineered for zero-cost local reproducibility, strict citation grounding, temporal regulatory validity, mandatory zero-hallucination abstention, and full operational auditability.

> Built end-to-end using **Spec-Driven Development** with [GitHub Spec Kit](.specify/memory/constitution.md) across five incremental specifications (`specs/001` → `specs/005`). All sample documents and queries use a 100% synthetic Spanish municipality (*Ayuntamiento de Ejemplo*) with zero private or third-party data.

---

## Why This Is Not a Toy RAG Wrapper

Most demo RAG repositories glue a PDF loader to a black-box framework and return unverified prose. Public-sector assistants fail in production for specific reasons that this architecture solves explicitly:

- **Real PostgreSQL Hybrid Search (`pgvector` + Spanish FTS + RRF):** Combines cosine vector similarity (`HNSW`) with accent-insensitive Spanish lexical search (`tsvector` + `unaccent` + `GIN` + `ts_rank_cd`) and fuses rankings via Reciprocal Rank Fusion (`1 / (k + rank)`), with an optional zero-PyTorch heuristic reranker.
- **SQL Pre-Filtered Regulatory Validity Control:** Re-ingesting the same PDF (SHA-256) is strictly idempotent; ingesting a newer annual ordinance automatically supersedes prior revisions (`vigente = false`). Queries filter `WHERE d.vigente = true` **before** vector and lexical ranking so repealed 2025 tariffs never leak into 2026 answers (while supporting explicit historical lookup for audits).
- **Two-Layer Anti-Hallucination & Strict Citation Verification:**
  1. **Pre-generation evidence gate** calibrated on `bge-m3` cosine similarity blocks out-of-scope questions deterministically before wasting an LLM call.
  2. **Post-generation validator** parses structured JSON defensively and verifies that every LLM-cited `chunk_id` exists in the retrieved active context—rejecting fabricated or ungrounded citations into safe abstention (`0%` hallucination on out-of-scope traps).
- **Dual-Mode Municipal UX (`/` Citizen Kiosk & `/admin` Management Console):**
  - **Citizen Kiosk (`GET /`):** Clean, zero-jargon resident interface with multi-turn conversational follow-up context, readable official document references, light/dark theme toggle, and one-click Human-in-the-Loop escalation generating trackable ticket codes (`ESC-2026-XXXX`).
  - **Management & Audit Console (`GET /admin`):** Backed by a persistent PostgreSQL `query_logs` table with live KPIs, per-query latency tracking, escalation review workflow (`pending` → `in_review` → `resolved` + staff notes), full per-query technical chunk/score audit snapshots (`RRF`, `Vector`, `BM25`, `Rerank`), an interactive Technical RAG Inspector lab, and the `Vigente`/`Derogada` corpus manager.
- **Zero-Cost Local Default + Server-Side Cloud Flexibility:** Runs 100% offline with Docker PostgreSQL + Ollama (`bge-m3` + `qwen2.5:7b-instruct`). OpenAI-compatible remote APIs are supported strictly via server-side `.env` variables (never via browser API key forms), including adaptive HTTP 400 omission of `temperature`/`response_format` for reasoning models.

---

## Architecture

```mermaid
flowchart TB
    subgraph Ingestion["1. Idempotent, Version-Aware Ingestion"]
        PDF["Municipal PDFs (sample_docs/ or POST /api/ingest)"]
        EXT["Page-by-Page Extractor + SHA-256 Hash"]
        CHK["Article/Section-Aware Spanish Chunker"]
        EMB1["Embedding Provider (Ollama bge-m3 / OpenAI-Compat / Mock)"]
        PDF --> EXT --> CHK --> EMB1
    end

    subgraph Storage["2. PostgreSQL 16 + pgvector"]
        DOCS["documents (doc_family, year, vigente, unique SHA-256)"]
        CHUNKS["document_chunks (vector(1024) HNSW + Spanish tsvector GIN)"]
        LOGS["query_logs (JSONB audit snapshots, ESC tickets, staff review)"]
        EMB1 --> DOCS
        EMB1 --> CHUNKS
    end

    subgraph Query["3. Grounded Hybrid Query Pipeline"]
        UI_K["Citizen Kiosk (GET /)"]
        UI_A["Management & Audit Console (GET /admin)"]
        ASR["Optional Local ASR (faster-whisper + hotwords)"]
        RET["SQL Pre-Filter (vigente=true) -> Vector Top-K + BM25 Top-K -> RRF -> Optional Rerank"]
        GATE["Evidence Gate (RRF + Cosine Threshold)"]
        LLM["Structured JSON LLM (Ollama qwen2.5:7b-instruct / OpenAI-Compat)"]
        VAL["Post-Gen Citation Validator + Escalation Draft Builder"]

        UI_K --> RET
        UI_A --> RET
        ASR --> RET
        CHUNKS --> RET
        RET --> GATE
        GATE -- "Insufficient evidence" --> VAL
        GATE -- "Evidence passed" --> LLM --> VAL
        VAL --> LOGS
        VAL --> UI_K
        VAL --> UI_A
    end
```

---

## Quickstart (3 Commands, Zero Cost)

### Prerequisites

- **Docker** (for `pgvector/pgvector:pg16`)
- **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/)
- **Ollama** running locally with `bge-m3` (embeddings) and `qwen2.5:7b-instruct` (generation):
  ```bash
  ollama pull bge-m3
  ollama pull qwen2.5:7b-instruct
  ```

### Run Locally in 3 Commands

```bash
# 1. Start PostgreSQL 16 + pgvector (host port defaults to 5434 to avoid local Postgres conflicts)
docker compose up -d

# 2. Install Python dependencies, initialize schema, and ingest the 5 synthetic Spanish PDFs (idempotent)
uv sync && uv run python -m scripts.ingest_samples

# 3. Launch the FastAPI server (Citizen Kiosk at / and Management Console at /admin)
uv run uvicorn civic_rag.api.app:app --reload
```

Open:
- **Citizen Kiosk (`Atención Ciudadana`):** http://127.0.0.1:8000/
- **Management & Audit Console (`Gestión y Auditoría`):** http://127.0.0.1:8000/admin
- **OpenAPI / Swagger Docs:** http://127.0.0.1:8000/docs

> **Using Neon Postgres, a LAN/on-premise GPU server, or OpenAI-compatible Cloud APIs:** Copy `.env.example` to `.env` and configure `DATABASE_URL` (e.g., Neon Postgres URI), `OLLAMA_BASE_URL` (e.g., `http://192.168.1.50:11434`), and/or `LLM_PROVIDER=openai_compatible` with `LLM_API_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY` (works with `llama.cpp`, `vLLM`, `LM Studio`, or cloud APIs). Credentials are read exclusively on the server.

---

## Visual Showcase

### 1. Citizen Kiosk (`GET /`) — Grounded Multi-Document Answer
Clean, zero-jargon resident experience combining the 2026 Procedures Catalog (`Ficha 1`) and 2026 Curb-Cut Fee Ordinance (`Artículo 4`, €45.00/m — zero leakage from repealed 2025 tariffs) with readable official references and a sticky auto-sizing composer:

![Citizen Kiosk showing a grounded multi-document answer with verifiable 2026 municipal citations](docs/screenshots/kiosk-grounded.png)

### 2. Citizen Kiosk (`GET /`) — Mandatory Abstention & Human-in-the-Loop Escalation
When a citizen asks an out-of-scope question (*aerotermia subsidies*), the assistant refuses to hallucinate, routes to the relevant municipal department, and issues a persistent tracking reference (`ESC-2026-0019`):

![Citizen Kiosk showing mandatory abstention and confirmed Human-in-the-Loop escalation ticket ESC-2026-0019](docs/screenshots/kiosk-escalation.png)

### 3. Management & Audit Console (`GET /admin`) — KPIs, Query History & Technical Audit
Municipal supervisors and engineers can monitor service KPIs, inspect per-query latency and retrieval mode, review pending escalations with staff notes, and audit the exact retrieved chunk snapshot (`RRF`, `Vector`, `BM25`, `Rerank`):

![Management and Audit Console displaying live KPIs, 5-column query history with latency, and escalation audit detail](docs/screenshots/admin-audit-console.png)

---

## Automated RAG Evaluation Results

All figures below were measured directly by running `uv run python -m evals.run_eval` against Docker PostgreSQL 16 (`pgvector`) + Ollama (`bge-m3` + `qwen2.5:7b-instruct`) over the 24-case golden dataset ([evals/golden_dataset.json](evals/golden_dataset.json): 6 `direct`, 6 `multi_doc`, 6 `temporal_validity`, 6 `abstention` traps). Full reproducible outputs are stored in [evals/results/latest_report.md](evals/results/latest_report.md) and [evals/results/latest_report.json](evals/results/latest_report.json).

### Retrieval Strategy Comparison (18 Answerable Cases, Top-5, `vigente = true`)

| Retrieval Strategy | Cases | Recall@5 | MRR | Active-Only Purity |
| --- | ---: | ---: | ---: | ---: |
| `bm25` (Spanish `tsvector` + `unaccent`) | 18 | 100.0% | 0.9444 | 100.0% |
| `vector` (`pgvector` HNSW cosine) | 18 | 100.0% | 0.8889 | 100.0% |
| `hybrid_rrf` (RRF `k=60`) | 18 | 100.0% | 0.8889 | 100.0% |
| **`hybrid_rrf_rerank`** (RRF + lightweight heuristic reranker) | **18** | **100.0%** | **1.0000** | **100.0%** |

### End-to-End Grounded Generation (24 Golden Cases)

| Metric | Measured Result |
| --- | ---: |
| Total golden cases | 24 (18 answerable / 6 out-of-scope traps) |
| **Valid Citation Rate** (100% verified against retrieved active chunks) | **100.0%** |
| **Temporal Validity Accuracy** (2026 tariffs only, 0% 2025 leakage) | **100.0%** |
| **Answer Factuality Rate** (required facts present, 0 forbidden leaks) | **100.0%** |
| **Abstention Accuracy** (out-of-scope traps abstained + escalation draft) | **100.0%** |
| **False Abstention Rate** (answerable queries) | **0.0%** |
| Average end-to-end query latency (local Ollama CPU/GPU) | 5,896.2 ms |

Run the suite yourself:

```bash
# Fast retrieval-only ablation (BM25 vs Vector vs Hybrid RRF vs Rerank)
uv run python -m evals.run_eval --retrieval-only

# Full end-to-end retrieval + grounded generation evaluation
uv run python -m evals.run_eval
```

---

## REST API & CLI Reference

### HTTP Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/` | Citizen Kiosk UI (*Atención Ciudadana*) |
| `GET` | `/admin` | Management, Audit & Technical RAG Inspector Console (*Gestión y Auditoría*) |
| `GET` | `/api/health` | Status of PostgreSQL/`pgvector`, embeddings, LLM, optional ASR, and active document count |
| `GET` | `/api/documents` | List indexed documents (`?only_active=true` filters to active revisions) |
| `POST` | `/api/ingest` | Multipart PDF upload (`file`, `title`, `doc_family`, `year`) with SHA-256 idempotency & auto-superseding |
| `POST` | `/api/query` | Grounded RAG query (`answer`, `citations`, `retrieved_chunks` + scores, `grounded`, `abstained`, `escalation_draft`, `query_id`) |
| `POST` | `/api/query/voice` | Optional local speech-to-text (`.wav`/`.ogg`/`.mp3`/`.webm`/`.m4a`) → grounded RAG response |
| `GET` | `/api/history` | Filterable persistent audit log (`review_status`, `abstained`, `channel`, `limit`, `offset`) |
| `GET` | `/api/history/stats` | Operational KPIs (total queries, grounded/abstention rates, pending escalations, average latency) |
| `GET` | `/api/history/{id}` | Full audit snapshot including retrieved chunks/scores and escalation draft |
| `POST` | `/api/history/{id}/escalate` | Idempotent citizen escalation submission assigning `ESC-YYYY-NNNN` |
| `PATCH` | `/api/history/{id}/review` | Civil-servant status update (`pending` / `in_review` / `resolved`) and internal notes |

### CLI Utilities

```bash
uv run python -m scripts.generate_sample_pdfs       # Regenerate the 5 synthetic Spanish PDFs deterministically
uv run python -m scripts.ingest_samples             # Initialize DB schema + idempotently ingest sample_docs/
uv run python -m civic_rag.cli serve --kiosk        # Launch locked-down public Citizen Kiosk mode
uv run python -m civic_rag.cli search "tarifa vado Zona A" --top-k 5
uv run python -m civic_rag.cli search "tarifa 38 euros vado 2025" --include-historical
```

---

## Security, Privacy & Kiosk Lock-Down Mode

Built with public-sector security hygiene from day one:

- **Dedicated Public Kiosk Lock-Down (`--kiosk` / `KIOSK_ONLY=true`):**
  ```bash
  uv run python -m civic_rag.cli serve --kiosk --host 0.0.0.0 --port 8000
  ```
  In Kiosk-Only mode, the server disables `/admin`, `/docs`, `/redoc`, `/openapi.json`, `/api/ingest`, `/api/documents`, and all history/review endpoints (HTTP `404`), hides the `/admin` switcher in the UI, and enforces `only_active = true` server-side—exposing strictly `/` (`Atención Ciudadana`), `/api/query`, `/api/query/voice` (if enabled), and citizen escalation confirmation (`POST /api/history/{id}/escalate`).
- **Server-Side-Only Credentials:** No API key inputs exist anywhere in HTML/JS; remote LLM/embedding keys are read exclusively from `.env`.
- **Injection & XSS Defenses:** 100% parameterized `psycopg` SQL queries, strict DOM `textContent` rendering (zero `innerHTML`, enforced by automated tests), same-origin default CORS, and file size/extension guards (`25 MiB` PDF, `20 MiB` audio).
- **Production Municipal Deployment Checklist:** Run the public kiosk instance with `--kiosk` behind TLS (Nginx/Caddy/Traefik), run a separate internal `/admin` instance behind municipal SSO/OIDC (e.g., Keycloak / Entra ID / Cl@ve), and apply a `query_logs` GDPR retention policy (e.g., 90-day purge of optional citizen contact fields).

---

## Optional Local Voice ASR (`[voice]` Extra)

Core installation (`uv sync`) has **zero** audio/PyTorch dependencies and starts cleanly without them. To enable local speech-to-text via `faster-whisper`:

```bash
uv sync --extra voice
```

Then set in `.env`:

```env
ASR_ENABLED=true
ASR_MODEL_SIZE=small
ASR_LANGUAGE=es
ASR_DEVICE=auto
ASR_HOTWORDS=vado,empadronamiento,declaración responsable,IBI,plusvalía,licencia de obra menor,ordenanza fiscal,terraza,sede electrónica
```

- **Lazy loading:** `faster_whisper` is imported only when voice transcription is actually called.
- **Automatic GPU → CPU fallback:** `ASR_DEVICE=auto` attempts `cuda` (`float16`) first and transparently falls back to `cpu` (`int8`) if CUDA/cuDNN is unavailable.
- **Context biasing:** A short curated list of Spanish municipal hotwords improves recognition of domain-specific administrative terms without overfitting general speech.

---

## Synthetic Sample Corpus (`sample_docs/`)

Generated deterministically by [scripts/generate_sample_pdfs.py](scripts/generate_sample_pdfs.py) for the fictional *Ayuntamiento de Ejemplo*:

1. `ordenanza_fiscal_vados_2025.pdf` (`ordenanza_fiscal_vados`, `2025`, `vigente = false`) — Superseded tariffs (€38.00/m Zona A, €28.00 plate) used to verify zero temporal leakage.
2. `ordenanza_fiscal_vados_2026.pdf` (`ordenanza_fiscal_vados`, `2026`, `vigente = true`) — Active 2026 tariffs (€45.00/m Zona A, €32.00 Zona B, €22.50 Zona C, €35.00 plate, PMR 50% & EV 25% discounts).
3. `ordenanza_ruidos_obras_menores_2026.pdf` (`ordenanza_ruidos_obras`, `2026`, `vigente = true`) — Minor works definition (< €30,000 PEM), weekday/Saturday schedules, decibel caps, and fines.
4. `catalogo_tramites_municipales_2026.pdf` (`catalogo_tramites`, `2026`, `vigente = true`) — Procedure sheets (curb cut, minor works declaration DR-02, empadronamiento, terrace license).
5. `bando_verano_terrazas_2026.pdf` (`bando_terrazas`, `2026`, `vigente = true`) — Seasonal summer terrace hours, Acoustically Saturated Zones (ZAS), and festival exceptions.

---

## Engineering Decisions & Trade-Offs

- **PostgreSQL + `pgvector` over a standalone vector database:** Keeping documents, validity metadata (`vigente`), dense vectors (`HNSW`), Spanish full-text search (`GIN`), and `query_logs` inside one ACID PostgreSQL instance eliminates cross-store sync bugs, guarantees atomic version superseding (`UNIQUE INDEX ... WHERE vigente = TRUE`), and allows true SQL pre-filtering before ranking. Trade-off: at multi-million-chunk scale, dedicated sharded vector stores can offer higher raw ANN throughput, which is unnecessary for municipal ordinance corpora.
- **Framework-free Python + SQL over LangChain/LlamaIndex:** Writing chunking, RRF fusion, prompt assembly, defensive JSON parsing, and citation validation directly in ~1,800 lines of typed Python keeps every score inspectable, avoids abstraction churn, and makes offline CI unit testing fast (~2 seconds).
- **Two-Layer Anti-Hallucination + Conversational Follow-Up Enrichment:** Empirical evaluation revealed a classic RAG closed-world fallacy where small 7B LLMs answer *"there is no aerotermia subsidy"* by citing an unrelated curb-cut ordinance. Combining a calibrated `bge-m3` cosine evidence gate (`0.54`) with explicit anti-closed-world prompting achieves 100% abstention on traps, while enriching short anaphoric citizen follow-ups (*"entonces ¿qué vale en la zona A?"*) with recent session turns lifts their similarity above `0.60` without sacrificing trap safety.
- **Adaptive HTTP 400 Parameter Omission for OpenAI-Compatible LLMs:** Several modern reasoning and provider-hosted OpenAI-compatible models reject `temperature` or `response_format` with HTTP `400`. `OpenAICompatLLMProvider` detects rejected optional parameters, immediately retries without consuming exponential backoff attempts, and remembers omissions for the rest of the run.
- **Zero-Build Vanilla Web UI + Role Separation:** Serving static modern HTML/CSS/JS (`light-dark()`, `field-sizing: content`, IME-safe Enter submit, native `<details>` accordions, container-query responsive tables, strict `textContent` rendering) directly from FastAPI preserves a 3-command local startup with zero Node toolchain overhead while cleanly separating citizen UX (`/`) from municipal governance and RAG debugging (`/admin`).

---

## Testing & CI

```bash
# Linter
uv run ruff check .

# Offline unit & FastAPI contract suite (runs in GitHub Actions without Docker/Ollama/API keys)
uv run pytest -m "not integration" -v

# Full suite including real PostgreSQL + pgvector integration tests
uv run pytest -v
```

---

## Spec-Driven Development Artifacts

- Project Constitution: [.specify/memory/constitution.md](.specify/memory/constitution.md)
- Spec 001 — Core Ingestion & Hybrid Retrieval: [specs/001-rag-core-ingestion/spec.md](specs/001-rag-core-ingestion/spec.md)
- Spec 002 — Grounded REST API & Automated Evals: [specs/002-grounded-api-and-evals/spec.md](specs/002-grounded-api-and-evals/spec.md)
- Spec 003 — Optional Voice ASR & Technical Inspector UI: [specs/003-voice-asr-and-inspector-ui/spec.md](specs/003-voice-asr-and-inspector-ui/spec.md)
- Spec 004 — Citizen Kiosk & Management Audit Console: [specs/004-citizen-kiosk-and-management/spec.md](specs/004-citizen-kiosk-and-management/spec.md)
- Spec 005 — CI, Showcase & Documentation: [specs/005-ci-docs-and-showcase/spec.md](specs/005-ci-docs-and-showcase/spec.md)

## License

Released under the [MIT License](LICENSE).
