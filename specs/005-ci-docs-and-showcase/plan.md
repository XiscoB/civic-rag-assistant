# Implementation Plan: Continuous Integration, Visual Showcase & Portfolio Documentation

**Branch**: `005-ci-docs-and-showcase` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

## Summary

Deliver the final open-source release polish: a zero-secret GitHub Actions CI workflow (`.github/workflows/ci.yml`), fresh screenshots of the finalized Citizen Kiosk (`/`) and Management & Audit Console (`/admin`) stored in `docs/screenshots/`, up-to-date empirical RAG benchmark metrics from running `python -m evals.run_eval` on the final codebase, and a clean senior-level English `README.md`.

## Tasks

- [x] T001 Author Spec 005 specification and plan
- [x] T002 Create `.github/workflows/ci.yml` (`ruff check .` + `pytest -m "not integration" -v` via `uv`)
- [x] T003 Re-run `uv run python -m evals.run_eval` on final code and verify `evals/results/latest_report.{md,json}`
- [x] T004 Capture 3 clean screenshots of final polished UI into `docs/screenshots/` (`kiosk-grounded.png`, `kiosk-escalation.png`, `admin-audit-console.png`)
- [x] T005 Write senior portfolio `README.md` with Mermaid architecture diagram, 3-command quickstart, real metrics, screenshots, API reference, and engineering trade-offs
- [x] T006 Run final `ruff check .` + `pytest -v` verification and commit Spec 005 cleanly
