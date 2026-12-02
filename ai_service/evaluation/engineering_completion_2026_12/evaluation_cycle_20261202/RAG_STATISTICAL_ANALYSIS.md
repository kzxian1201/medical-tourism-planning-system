# RAG statistical analysis

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | OFFLINE_BENCHMARK |
| Procedure | paired sign-flip permutation (10,000, seed 20261202) + Holm over 6 pairs; percentile bootstrap 95% CIs (10,000) |


## Runtime KB, pre-declared primary endpoint: nDCG@3, held-out answerable (n = 40)

| Pair | Mean diff | Raw p | Holm p |
|---|---|---|---|
| keyword vs bm25 | -0.262 | 0.0002 | 0.001 |
| keyword vs dense | -0.269 | 0.0021 | 0.0084 |
| keyword vs hybrid | -0.311 | 0.0001 | 0.0006 |
| bm25 vs dense | -0.006 | 0.8938 | 0.8938 |
| bm25 vs hybrid | -0.049 | 0.0884 | 0.2652 |
| dense vs hybrid | -0.042 | 0.1383 | 0.2766 |

## Runtime KB, Hit@3, all answerable (n = 59)

| Pair | Mean diff | Raw p | Holm p |
|---|---|---|---|
| keyword vs bm25 | -0.271 | 0.0001 | 0.0006 |
| keyword vs dense | -0.271 | 0.0003 | 0.0012 |
| keyword vs hybrid | -0.288 | 0.0001 | 0.0006 |
| bm25 vs dense | +0.000 | 1.0 | 1.0 |
| bm25 vs hybrid | -0.017 | 1.0 | 1.0 |
| dense vs hybrid | -0.017 | 1.0 | 1.0 |

## Benchmark corpus, primary endpoint Recall@3 on NL queries (1 Dec, n = 36)

| Pair | Raw p | Holm p |
|---|---|---|
| keyword vs bm25 | 0.0001 | 0.0006 |
| keyword vs dense_offline | 0.0001 | 0.0006 |
| keyword vs hybrid_offline | 0.0001 | 0.0006 |
| bm25 vs hybrid_offline | 0.0616 | 0.1848 |
| bm25 vs dense_offline | 0.2148 | 0.4296 |
| dense_offline vs hybrid_offline | 0.7411 | 0.7411 |

## Interpretation

- On both corpora, keyword is significantly worse than every ranked method (Holm p <= 0.0084 on the runtime KB).
- **BM25, dense and hybrid are not separable** on either corpus (smallest Holm p among them:
  0.2652 runtime KB, 0.1848 benchmark).
  Hybrid's point estimates are highest on both, so a real but small advantage is plausible; these samples cannot show it.
- Hybrid's advantage concentrates in the planner-style cell (n = 8), too small for a separate test.
- All queries are AI-authored; the intervals describe resampling of these queries, not of real user traffic.
- No significance claim is made for abstention (n = 9) or per-category cells.
