# Retrieval performance (2026-12-01)

**Run:** `results/rag-perf-20261201T150821Z.json` (`run_performance.py`).
- **Measures retrieval only.** These numbers must not be compared with planner or LLM latency: a live L-B answer took 1,252 ms at p50.
- **Environment:** Python 3.11.9, Windows 11 (10.0.26200), Intel 64 Family 6 Model 186, 12 logical CPUs, 15.7 GB RAM (5.1 GB free at the start; gate 3 GB), SQLite 3.45.1, numpy 2.4.6.
- **Procedure:**
  - One full warm-up pass, discarded, then 5 repetitions, timed with `time.perf_counter`.
  - Peak Python heap measured with `tracemalloc` in a separate pass. This excludes SQLite's C allocations.

## Benchmark corpus (101 chunks; 41 queries × 5 = 205 timings each)

| Strategy | Mean ms | p50 ms | p95 ms | Peak heap KiB | Note |
|---|---|---|---|---|---|
| keyword: full tool path (SQLite read + JSON parsing + match) | 3.83 | 3.68 | 4.70 | 189.5 | runtime |
| bm25: full tool path | 5.77 | 5.54 | 6.80 | 623.9 | runtime |
| bm25: module (FTS5 build + query) | 1.46 | 1.39 | 1.74 | 3.9 | runtime code |
| bm25: FTS5 index build alone (repeated on every call) | 1.23 | 1.16 | 1.49 | — | about 84% of the BM25 module time |
| dense_offline: search only | 0.021 | 0.020 | 0.021 | 3.1 | **offline**; npz load 1.06 ms; query encoding excluded (12.4 ms p50 in final_eval_v1) |
| hybrid_offline: bm25 + dense search + RRF | 1.56 | 1.45 | 2.12 | — | **offline**; query encoding excluded |

## Runtime KB copy (per category; 2 queries × 5 = 10 timings each, so a small sample)

| Category (records) | keyword p50 / p95 ms | bm25 p50 / p95 ms | keyword / bm25 peak heap KiB |
|---|---|---|---|
| hospital (8) | 7.8 / 17.3 | 9.7 / 23.8 | 64 / 98 |
| treatment (5) | 9.2 / 15.8 | 8.1 / 9.1 | 39 / 53 |
| airport (6,632) | 89.3 / 108.4 | **160.7 / 177.9** | 6,615 / **32,927** |

## Findings

1. On small categories both runtime strategies take a few to about 10 ms. Retrieval is not the latency bottleneck next to model calls.
2. **BM25 scales poorly as implemented.**
   - It rebuilds an in-memory FTS5 index from all of a category's rows on every lookup.
   - On the 6,632-record airport category it is about 1.8× slower than keyword (161 vs 89 ms at p50) and uses about 5× the Python heap (32 MB).
   - A persistent FTS index or a cache keyed by category and content hash would remove this. **Proposed, not implemented**: it is a runtime change that a measured need does not yet require.
3. Dense search over 101 precomputed vectors is negligible (0.02 ms). The cost of a real runtime dense path would be query encoding (about 12 ms) plus a document-vector store (see `RAG_RUNTIME_INTEGRATION_REPORT.md` §F).
4. These numbers come from a single machine with a warm cache and small repetition counts. They indicate relative cost and are not service-level figures.
