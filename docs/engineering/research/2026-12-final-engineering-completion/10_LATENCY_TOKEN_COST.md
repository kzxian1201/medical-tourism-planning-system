# 10 — Latency, token usage and cost (2026-12-04)

**Evidence class:** MOCK_EVALUATION (journeys) and LOCAL measurement (retrieval). **No live LLM timing, token count or cost exists.**

**Environment:**
- One Windows 11 machine, Python 3.11, CPU only, single process.
- No other suites running concurrently; 4.0–4.2 GB RAM free.

**Small samples:** percentiles from n = 30 are **indicative, not statistically robust**. p90 and p95 sit only a few observations apart.

## 1. Categories, measured separately

| # | Category | n | p50 ms | p90 ms | p95 ms | max ms | Mode / cache |
|---|---|---|---|---|---|---|---|
| 1 | Local application overhead: whole journey of 4 requests (API, graph, guards, HITL, SSE) | 30 | 211.1 | 264.8 | 265.7 | 294.2 | MOCK; in-process; warm after journey 1 (cold 217.9) |
| 1a | Per request: medical / travel / logistics / finalize | 30 each | 53.3 / 54.7 / 47.9 / 48.1 | 63.4 / 78.0 / 62.4 / 63.3 | 63.8 / 78.7 / 63.3 / 63.7 | 76.4 / 79.1 / 63.5 / 78.3 | MOCK |
| 1b | Nodes: input_guard / medical_dept / planner / finalize / output_guard | 30 | 2 / 12 / 8.5 / 6 / 2 | 3 / 25 / 17 / 11 / 4 | 4 / 26 / 20 / 12 / 4 | 4 / 29 / 22 / 14 / 4 | MOCK (whole-ms resolution) |
| 2 | Retrieval, evaluation corpus, per query: BM25 / TF-IDF / KW_OVERLAP / DENSE (search only) / HYBRID | 41 | 1.40 / 0.08 / 0.08 / 0.02 / 1.48 | — | see JSON | see JSON | LOCAL; DENSE uses precomputed vectors (+ query encoding p50 ≈ 12 ms, recorded on 2026-12-01) |
| 2a | Retrieval, runtime KB: BM25, airport (6,632 records) / hospital (8) | 9 | 23.4 / 0.3 | — | — | 26.4 / 0.5 | LOCAL; index rebuilt each call (runtime behaviour) |
| 3 | Reranking: bi-encoder rescoring of 10 / 20 / 50 candidates | 36 | 0.012 / 0.021 / 0.047 | — | — | — | LOCAL; excludes query encoding. **Cross-encoder: NOT_RUN** |
| 4 | Tool execution: `calculate_budget_tool` | 30 | 5 | 8 | 8 | 10 | MOCK journey |
| 5 | Mock agent latency | — | included in rows 1b and 4 | | | | Scripted, no model |
| 6 | Actual LLM latency, TTFT | **0** | NOT AVAILABLE | | | | Not authorised |

**Run-to-run variation:**
- The same benchmark gave a journey p50 of 332 ms on 2026-12-03 and 211 ms today, on the same machine.
- Background load differs between runs. Treat these as order-of-magnitude orchestration costs, not targets.

**Sources:**
- `results/perf_benchmark_mock.json` (`test_master_perf_benchmark_20261203.py`, now with p90).
- `rag_ablation/results/rag_ablation_2026-12-04.json`.
- Doc 04 §1 (runtime KB timing).

## 2. Token usage

| Field | Status |
|---|---|
| Input / output / total tokens, model, provider, call role, workflow, retry count, fallback status | **Instrumented**: run-report fields, doc 06 §4 |
| Values in this sprint | **UNKNOWN / NOT_AVAILABLE.** No model was called |
| Only prior live record (1 Dec, `gemini-3.5-flash-lite`, owner-run) | Input p50 2,938 tokens/call, output max 73 (`live_llm_preparation_2026_12/LIVE_EVALUATION_BUDGET.md`). Different model and code version: **not** a measurement of the current system |

## 3. Cost

| Class | Value |
|---|---|
| Measured cost | None (no provider reports one) |
| Estimated cost | None. It needs both reported tokens and a configured dated price, and neither exists for the current system |
| Pricing assumptions | None configured. The live-run planning ceilings in `LIVE_EVALUATION_BUDGET.md` are **planning bounds**, not expenditure |
| Unknown | Per call, per workflow, per successful task: all UNKNOWN |

**No unit-economics claim can be made.** Closing this needs the owner-authorised live run in doc 13, with a dated price table, which records reported tokens and the estimated cost per call and per journey.
