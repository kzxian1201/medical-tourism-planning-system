# RAG final method comparison

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | OFFLINE_BENCHMARK (real tool code path; dense = precomputed vectors) |
| Run | `rkb-pq-20261202T044045Z.json` (sha `41fe5c20e435`); rankings identical to the closure run: True |
| Dataset | RKB-PQ v1.0 (sha `c3a5f398001b`, unchanged, AI-authored); KB sha `0784932f6353` |


## Methods as implemented

| Method | Algorithm | Query preprocessing | Filtering | Runtime dependencies | Startup / index | Runtime status |
|---|---|---|---|---|---|---|
| keyword | every query term must occur (case-folded substring) in name + data | whitespace split, H-2 alias | category; IC-1 treatment identity | none | none | **default** |
| bm25 | SQLite FTS5 bm25 (k1 1.2, b 0.75), OR of words | `[0-9a-z]+`, de-duplicated | category; IC-1 | SQLite FTS5 (stdlib) | FTS index rebuilt per lookup | **genuine, selectable** |
| dense | cosine of L2-normalised MiniLM-L6-v2 vectors | as bm25 | category; IC-1 | onnxruntime + tokenizers + model | encodes all category docs per lookup | **not runtime ready** (no encoder; falls back to bm25 with a note) |
| hybrid | RRF (k 60, depth 10) of bm25 + dense | as bm25 | category; IC-1 | as dense | as dense | **not runtime ready** (same fallback) |

## Retrieval relevance (held-out answerable, n = 40; tool top 3)

| Method | Hit@1 | Hit@3 | MRR@3 | nDCG@3 | Recall@3 (capped) | P@3 | nDCG@3 95% CI |
|---|---|---|---|---|---|---|---|
| keyword | 0.675 | 0.700 | 0.683 | 0.668 | 0.675 | 0.325 | [0.5238, 0.8057] |
| bm25 | 0.950 | 0.975 | 0.963 | 0.943 | 0.946 | 0.450 | [0.8744, 0.9908] |
| dense | 0.950 | 0.975 | 0.963 | 0.937 | 0.946 | 0.467 | [0.8745, 0.9829] |
| hybrid | 1.000 | 1.000 | 1.000 | 0.988 | 0.983 | 0.483 | [0.9707, 1.0] |

All answerable (n = 59): Hit@3 keyword 0.712, bm25 0.983, dense 0.983, hybrid 1.000.

## Statistical comparison (paired, identical queries)

| Pair | Mean diff nDCG@3 | 95% CI | Cohen's dz | Wins / ties / losses |
|---|---|---|---|---|
| bm25 - keyword | +0.275 | [0.1466, 0.4117] | 0.645 | 14/25/1 |
| hybrid - bm25 | +0.045 | [0.0, 0.1021] | 0.271 | 4/35/1 |
| dense - bm25 | -0.006 | [-0.0873, 0.0714] | -0.024 | 4/29/7 |
| hybrid - dense | +0.051 | [0.0086, 0.1137] | 0.297 | 7/33/0 |

Holm-corrected sign-flip p: keyword vs hybrid 0.0006, keyword vs bm25 0.001, keyword vs dense 0.0084, dense vs hybrid 0.0519, bm25 vs hybrid 0.2374, bm25 vs dense 0.8887.
BM25 is clearly better than keyword (p 0.001, CI excludes 0). Hybrid's +0.045
over BM25 is **not significant** (Holm p 0.2374; CI touches 0; 35 of 40 ties).

## Operational

Tool latency (5 reps x 68 queries, real tool, KB copy; dense/hybrid exclude encoding):
keyword p50 17.031 ms / p95 26.639 ms, bm25 p50 18.122 ms / p95 28.319 ms, dense p50 19.099 ms / p95 29.162 ms, hybrid p50 18.708 ms / p95 28.348 ms.
Encoding cost for dense/hybrid as implemented (2 Dec, isolated venv): up to 580 ms per lookup, +266 MiB.
Failure rate: 0 failed calls in 340 timed calls per method.
