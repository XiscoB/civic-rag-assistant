# civic-rag-assistant — Automated RAG Evaluation Report

- **Generated (UTC)**: `2026-12-15T17:37:37Z`
- **Embedding model**: `ollama/bge-m3`
- **LLM model**: `ollama/qwen2.5:7b-instruct`

## 1. Retrieval Strategy Comparison (Answerable Cases, Top-5, `vigente = true`)

| Retrieval Strategy | Cases | Recall@5 | MRR | Active-Only Purity |
| --- | ---: | ---: | ---: | ---: |
| `bm25` | 18 | 100.0% | 0.9444 | 100.0% |
| `vector` | 18 | 100.0% | 0.8889 | 100.0% |
| `hybrid_rrf` | 18 | 100.0% | 0.8889 | 100.0% |
| `hybrid_rrf_rerank` | 18 | 100.0% | 1.0000 | 100.0% |

## 2. End-to-End Grounded Generation Metrics (Hybrid RRF)

| Metric | Score |
| --- | ---: |
| Total golden cases | 24 (18 answerable / 6 trap) |
| Valid Citation Rate (grounded answers) | 100.0% |
| Temporal Validity Accuracy (2026 vs 2025) | 100.0% |
| Answer Factuality Rate (required terms, 0 leaks) | 100.0% |
| Abstention Accuracy (out-of-scope traps) | 100.0% |
| False Abstention Rate (answerable cases) | 0.0% |
| Average Query Latency | 5896.2 ms |

> All 24 golden evaluation cases passed.
