# Feature Specification: Continuous Integration, Visual Showcase & Portfolio Documentation

**Feature Branch**: `005-ci-docs-and-showcase`

**Created**: 2026-12-16

**Status**: Final

**Input**: User description: "Spec 005: GitHub Actions CI workflow running ruff check and offline pytest suite without GPU or API keys, clean final UI showcase screenshots (Citizen Kiosk grounded multi-doc + escalation ticket, and Management & Audit Console with KPIs, latency column, and chunk score audit), and a senior-grade English portfolio README.md with Mermaid architecture diagram, 3-command local startup, real empirical evaluation tables from evals/results/latest_report.md, API reference, and transparent architectural decisions and trade-offs."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reproducible Zero-Secret GitHub Actions CI (Priority: P1)

As a repository maintainer or contributor, I want an automated GitHub Actions CI workflow that runs `ruff check .` and the full offline `pytest -m "not integration"` suite on every push and pull request using Python 3.12 and `uv` without requiring Docker, Ollama, GPU, or external API keys.

**Why this priority**: Enforces Constitutional Principle VII and proves to external reviewers that every deterministic RAG component and FastAPI contract is continuously verified in green CI.

**Independent Test**: Verify `.github/workflows/ci.yml` syntax, run the exact CI commands locally (`uv sync --locked`, `uv run ruff check .`, `uv run pytest -m "not integration" -v`), and confirm 100% pass with zero external dependencies.

**Acceptance Scenarios**:

1. **Given** a push or pull request to `main`, **When** GitHub Actions runs `.github/workflows/ci.yml`, **Then** it installs dependencies with `uv`, runs `ruff check .`, and executes the offline `pytest` suite covering chunking, RRF fusion, idempotency, validity versioning, embeddings, LLM adaptive 400 fallback, citation validation, abstention, voice ASR lazy loading/fallback, history/escalation API, and UI routes.

---

### User Story 2 - Senior-Grade Portfolio `README.md` with Real Metrics & Showcase Screenshots (Priority: P1)

As an engineering recruiter, municipal technical lead, or open-source developer discovering `civic-rag-assistant`, I want a clear, authoritative English `README.md` that explains why this is a production RAG architecture (not a toy wrapper), visualizes the full pipeline with a Mermaid diagram, lets me boot the stack in 3 commands at zero cost, displays real measured evaluation metrics (`BM25 vs Vector vs Hybrid RRF vs Hybrid + Rerank`), embeds crisp UI screenshots of both `/` (Citizen Kiosk) and `/admin` (Management & Audit Console), and transparently documents key architectural trade-offs.

**Why this priority**: Translates the underlying engineering depth into immediate clarity for both technical portfolio reviewers and municipal decision-makers.

**Independent Test**: Verify every metric in `README.md` matches `evals/results/latest_report.md` verbatim, every embedded screenshot path exists under `docs/screenshots/`, every CLI/startup command matches actual module entrypoints, and zero fabricated metrics or real private municipal data appear anywhere.

**Acceptance Scenarios**:

1. **Given** `README.md` at repository root, **When** read on GitHub, **Then** it renders a valid Mermaid architecture diagram, 3-command quickstart, real empirical retrieval + end-to-end metrics tables copied directly from `evals/results/latest_report.md`, embedded screenshots of Citizen Kiosk and Management & Audit Console, REST API summary, optional Voice ASR instructions, and an honest Engineering Decisions & Trade-Offs section.

## Requirements *(mandatory)*

- **FR-001**: System MUST include `.github/workflows/ci.yml` executing `ruff check .` and `pytest -m "not integration" -v` on `ubuntu-latest` with Python 3.12 and `uv`.
- **FR-002**: System MUST include clean, high-resolution screenshots of the final polished UI under `docs/screenshots/` covering: (a) Citizen Kiosk grounded multi-doc answer (`kiosk-grounded.png`), (b) Citizen Kiosk abstention + `ESC-2026-XXXX` escalation ticket (`kiosk-escalation.png`), and (c) Management & Audit Console with KPIs, latency column, and chunk score audit (`admin-audit-console.png`).
- **FR-003**: System MUST provide a comprehensive English `README.md` containing: problem statement, Mermaid architecture diagram, 3-command quickstart, real evaluation tables directly from `evals/results/latest_report.md`, embedded screenshots, API reference, optional Voice ASR setup, Spec-Driven Development index, and Engineering Decisions & Trade-Offs (why `pgvector` over separate vector DB, why framework-free Python + SQL over LangChain/LlamaIndex, why curated short hotwords for ASR, why adaptive HTTP 400 parameter omission for OpenAI-compatible LLMs, and dual-mode Kiosk vs Management UX).
- **FR-004**: All reported metrics in `README.md` MUST match the latest real execution of `python -m evals.run_eval` against Docker PostgreSQL (`pgvector`) + Ollama (`bge-m3` + `qwen2.5:7b-instruct`).

## Success Criteria *(mandatory)*

- **SC-001**: Local execution of the exact CI commands (`uv run ruff check .` and `uv run pytest -m "not integration" -v`) passes with zero errors and 100% test pass rate.
- **SC-002**: All 3 final UI screenshots exist in `docs/screenshots/` and visually reflect the final polished UI (sticky footer, theme toggle, latency column, Citizen Kiosk + Management Console).
- **SC-003**: Every benchmark number in `README.md` matches `evals/results/latest_report.json` / `latest_report.md` with zero fabricated figures.
