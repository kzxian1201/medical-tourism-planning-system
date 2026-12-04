# 11 — Performance, latency, tokens and cost (2026-12-04)

Every value below is labelled with what it measures. Mock workflow latency is **not** model latency. No token count is inferred from prompt length. No unverified price is used as cost.

| # | Measure | Value | Evidence class | Source |
|---|---|---|---|---|
| 1 | Retrieval-only latency, evaluation corpus (101 chunks), p50 per query | BM25 3.1 ms; Hybrid 3.2 ms (+≈12 ms dense query encoding); Dense 0.05 ms (+≈12 ms); TF-IDF 0.18 ms; overlap 0.30 ms; KW_R0 8.1 ms. The 2026-12-04 morning run: BM25 1.4 ms, Hybrid 1.5 ms; the difference is machine load. | Local computation | `rag_ablation_2026-12-04-ce.json` |
| 1b | Cross-encoder rerank, per query | top 10: 0.78–1.41 s; top 20: 1.56–2.96 s; top 50: 4.3 s. Single-thread CPU. | Local model | `ce_latency.json`, doc 05 |
| 1c | Cross-encoder memory | +146 MB working set after load; peak 485 MB | Local model | `ce_latency.json` |
| 2 | Mock / scripted workflow latency (30 journeys) | Journey p50 211 ms, p95 266 ms. Per step p50 48–55 ms. | MOCK, in-process, scripted agents | previous package `perf_benchmark_mock.json` (reused, not re-run) |
| 3 | Actual model latency | **NOT_MEASURED** | — | needs authorised live run L-A |
| 4 | Time to first token | **NOT_MEASURED** | — | instrumentation present (callbacks / decision trace) |
| 5 | Total generation latency | **NOT_MEASURED** | — | same |
| 6 | Input tokens | **NOT_MEASURED**; provider-reported usage only, never estimated | — | `cost_guard.py` records reported usage when a live call happens |
| 7 | Output tokens | **NOT_MEASURED** | — | same |
| 8 | Estimated cost | **NOT_MEASURED**: no dated, verified price is configured | — | `pricing_registry.py` (empty by default; each entry needs source, effective date and verification) |
| 9 | Provider-reported cost | **NOT_AVAILABLE** | — | no live call |
| 10 | Retry / fallback overhead | Mock only: AG-10 scenarios. Fallback overhead is 0, because no fallback can activate. Live overhead NOT_MEASURED. | MOCK | doc 10 |

**Pricing record:**
- No price is configured. No model identifier carries a verified price, effective date or source.
- The live-run ceilings in the earlier `LIVE_EVALUATION_BUDGET.md` are planning bounds, not expenditure.
