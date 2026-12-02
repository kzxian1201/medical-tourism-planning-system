# Rigorous retrieval benchmark (2026-12-01)

**Run:** `results/rag-rigorous-20261201T150742Z.json`, config in `results/benchmark_config.json`, per-query rows in `results/per_query_results.csv`. Method: `RAG_EVALUATION_METHODOLOGY.md`. Evidence class: **offline benchmark**.

`dense_offline` and `hybrid_offline` use dense vectors computed offline. They are **not** runtime capabilities.

`rag-rigorous-20261201T150648Z.json` was the first run. It has identical metrics but did not record the chunking configuration, so it is superseded and kept.

## Configuration (from the run)

| Item | Value |
|---|---|
| Corpus | final-eval-v1.0, 101 chunks, chunks sha `5332413aac6e284e…` |
| Queries | Ground Truth v1.1 sha `e87b557223cbd67e…` (labels identical to v1.0 sha `f51ccc351d1df66e…`); 36 scorable + 5 unanswerable / out-of-scope; 58 judgments |
| Chunking | Wikipedia: ≤ 900 words per article, packed greedily on paragraph boundaries to about 170 words (max 230); data tables: one rendered table per document |
| Indexed text | chunk title + text |
| Keyword | production tool: strict AND of case-folded whitespace terms, H-2 alias, TOP_K = 3 |
| BM25 | SQLite FTS5 `bm25()` (k1 1.2, b 0.75), sqlite 3.45.1, `unicode61 remove_diacritics 2`, [0-9a-z]+ words OR-ed; no stop-words or stemming |
| Dense | sentence-transformers/all-MiniLM-L6-v2 (ONNX export, local cache); 384 dimensions; attention-masked mean pooling, L2-normalised; cosine (dot product); exact search; vectors sha `9b94d1f316bf9f55…` |
| Fusion | RRF, k = 60, input depth 10 per list, ties broken by chunk id |
| Reranking | none exists |
| Ks / candidate depth | 1, 3, 5, 10 / 10 |
| Environment | Python 3.11.9, Windows-10-10.0.26200-SP0, 12 logical CPUs, numpy 2.4.6 |
| Determinism | rankings are deterministic (ties by id); bootstrap seed 20261201 |

## Runtime genuineness probe (actual runtime code)

| Setting | Effective | Genuine | Note |
|---|---|---|---|
| keyword | keyword | yes |  |
| bm25 | bm25 | yes |  |
| dense | bm25 | **no (fallback)** | dense requested but no dense encoder is available; bm25 used instead |
| hybrid | bm25 | **no (fallback)** | hybrid requested but no dense encoder is available; bm25 used instead |

## Main results: natural-language queries (primary variant), mean [95% bootstrap CI], n = 36

| Strategy | Recall@3 | Recall@5 | P@3 | Hit@3 | MRR@10 | nDCG@5 | GroupedR@3 |
|---|---|---|---|---|---|---|---|
| keyword | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 0.000 |
| bm25 | 0.821 [0.699, 0.931] | 0.880 [0.770, 0.972] | 0.324 [0.278, 0.380] | 0.889 [0.778, 0.972] | 0.814 [0.708, 0.910] | 0.816 [0.710, 0.913] | 0.819 |
| dense_offline | 0.898 [0.801, 0.977] | 0.929 [0.850, 0.991] | 0.370 [0.315, 0.426] | 0.944 [0.861, 1.000] | 0.849 [0.756, 0.933] | 0.862 [0.776, 0.937] | 0.921 |
| hybrid_offline | 0.922 [0.838, 0.986] | 0.939 [0.861, 1.000] | 0.380 [0.324, 0.444] | 0.972 [0.917, 1.000] | 0.934 [0.865, 0.986] | 0.925 [0.855, 0.980] | 0.917 |

Additional points per K:

| Strategy | recall@1 | recall@10 | precision@1 | precision@5 | precision@10 | hit@1 | hit@10 | mrr@3 | ndcg@3 | ndcg@10 |
|---|---|---|---|---|---|---|---|---|---|---|
| keyword | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| bm25 | 0.662 | 0.985 | 0.722 | 0.222 | 0.136 | 0.722 | 1.000 | 0.796 | 0.784 | 0.854 |
| dense_offline | 0.664 | 0.973 | 0.750 | 0.239 | 0.136 | 0.750 | 1.000 | 0.838 | 0.850 | 0.874 |
| hybrid_offline | 0.789 | 0.971 | 0.889 | 0.244 | 0.133 | 0.889 | 1.000 | 0.931 | 0.918 | 0.930 |

Keyword's P@5 and P@10 are capped by its TOP_K = 3.

## Keyword-style queries (sensitivity), n = 36

| Strategy | Recall@3 | Recall@5 | P@3 | Hit@3 | MRR@10 | nDCG@5 | GroupedR@3 |
|---|---|---|---|---|---|---|---|
| keyword | 0.838 [0.718, 0.944] | 0.838 [0.718, 0.944] | 0.352 [0.287, 0.426] | 0.889 [0.778, 0.972] | 0.815 [0.694, 0.917] | 0.805 [0.693, 0.903] | 0.833 |
| bm25 | 0.852 [0.732, 0.949] | 0.925 [0.833, 1.000] | 0.361 [0.296, 0.435] | 0.889 [0.778, 0.972] | 0.847 [0.745, 0.938] | 0.861 [0.765, 0.943] | 0.847 |
| dense_offline | 0.764 [0.630, 0.885] | 0.837 [0.717, 0.940] | 0.315 [0.250, 0.380] | 0.833 [0.694, 0.944] | 0.797 [0.681, 0.903] | 0.781 [0.665, 0.885] | 0.787 |
| hybrid_offline | 0.871 [0.760, 0.963] | 0.953 [0.877, 1.000] | 0.361 [0.306, 0.426] | 0.917 [0.806, 1.000] | 0.889 [0.799, 0.965] | 0.899 [0.821, 0.964] | 0.866 |

**Finding.** On short keyword queries, the production keyword tool is close to BM25 and hybrid (Recall@3 0.838 vs 0.852 vs 0.871; all CIs overlap). Its 0.000 on natural-language questions is a property of query phrasing: the strict AND match fails on full sentences. The relevant question for the runtime is therefore what the planner actually sends. That is not yet observed, because the live tool queries were never logged (`RAG_RUNTIME_INTEGRATION_REPORT.md`).

## Per category (nl, Recall@3; n per category in brackets; descriptive only)

| Category | keyword | bm25 | dense_offline | hybrid_offline |
|---|---|---|---|---|
| facility_institutional (10) | 0.000 | 0.900 | 1.000 | 1.000 |
| freshness_conflict (5) | 0.000 | 0.700 | 0.833 | 0.800 |
| healthcare_travel_guidance (6) | 0.000 | 1.000 | 0.833 | 1.000 |
| official_service_information (8) | 0.000 | 0.632 | 0.897 | 0.897 |
| transport_logistics (7) | 0.000 | 0.857 | 0.857 | 0.857 |

## Per answerability class (nl, Recall@3 / Hit@3)

| Class | keyword | bm25 | dense_offline | hybrid_offline |
|---|---|---|---|---|
| ANSWERABLE (32) | 0.000 / 0.000 | 0.846 / 0.875 | 0.912 / 0.938 | 0.943 / 0.969 |
| CONFLICTING_EVIDENCE (4) | 0.000 / 0.000 | 0.625 / 1.000 | 0.792 / 1.000 | 0.750 / 1.000 |

- On conflicting queries all methods find at least one side (Hit@3 = 1.0).
- Fewer find both sides: Recall@3 is 0.63–0.79.

## Unanswerable / out-of-scope queries (n = 5)

| Variant | keyword | bm25 | dense_offline | hybrid_offline |
|---|---|---|---|---|
| nl: returned anything / related chunk in top 3 | 0/5, 0/5 | 5/5, 2/5 | 5/5, 3/5 | 5/5, 3/5 |
| kw: returned anything / related chunk in top 3 | 0/5, 0/5 | 5/5, 1/5 | 5/5, 1/5 | 5/5, 1/5 |

**No ranked method abstains.** Each always returns chunks. Keyword returns nothing on these queries, but also nothing on 36/36 answerable natural-language queries, so an empty result is not a usable abstention signal (`RAG_ANSWERABILITY_REPORT.md`).

## Exploratory ablations (same 36 queries, no separate tuning set; not used to choose anything)

Diff vs default, with paired 95% CI:

| Ablation | Recall@3 nl (diff [CI]) | MRR@10 nl (diff [CI]) | Recall@3 kw (diff [CI]) |
|---|---|---|---|
| hybrid rrf_k=10 (default 60) | 0.922 (+0.000 [+0.000, +0.000]) | 0.934 (+0.000 [+0.000, +0.000]) | 0.871 (+0.000 [+0.000, +0.000]) |
| hybrid rrf_k=30 (default 60) | 0.922 (+0.000 [+0.000, +0.000]) | 0.934 (+0.000 [+0.000, +0.000]) | 0.871 (+0.000 [+0.000, +0.000]) |
| hybrid rrf_k=100 (default 60) | 0.922 (+0.000 [+0.000, +0.000]) | 0.934 (+0.000 [+0.000, +0.000]) | 0.871 (+0.000 [+0.000, +0.000]) |
| hybrid fusion input depth=5 (default 10) | 0.911 (-0.011 [-0.031, +0.000]) | 0.912 (-0.022 [-0.062, +0.000]) | 0.843 (-0.028 [-0.083, +0.000]) |
| hybrid fusion input depth=20 (default 10) | 0.935 (+0.014 [+0.000, +0.042]) | 0.934 (+0.000 [+0.000, +0.000]) | 0.871 (+0.000 [+0.000, +0.000]) |
| hybrid fusion input depth=50 (default 10) | 0.935 (+0.014 [+0.000, +0.042]) | 0.934 (+0.000 [+0.000, +0.000]) | 0.871 (+0.000 [+0.000, +0.000]) |
| bm25 tokenizer=porter stemming (default unicode61) | 0.795 (-0.026 [-0.083, +0.005]) | 0.841 (+0.027 [-0.045, +0.099]) | 0.838 (-0.014 [-0.042, +0.000]) |
| hybrid with porter bm25 | 0.922 (+0.000 [+0.000, +0.000]) | 0.958 (+0.024 [-0.009, +0.069]) | 0.898 (+0.028 [+0.000, +0.083]) |
| bm25 query=AND of terms (default OR) | 0.000 (-0.821 [-0.931, -0.699]) | 0.000 (-0.814 [-0.910, -0.708]) | 0.810 (-0.042 [-0.167, +0.083]) |

**Not evaluated, with reasons:**

- **bm25 k1/b**: SQLite FTS5 bm25() fixes k1 = 1.2, b = 0.75 (only column weights are configurable)
- **weighted score fusion**: not implemented in the repository; adding and choosing weights on the only test set would be tuning on the test set (proposed experiment)
- **reranking**: no reranker exists in the repository or the environment (proposed experiment)
- **category filtering**: the benchmark corpus is a single category; category effects were only observed in the runtime-KB replay, which uses reconstructed queries
- **runtime dense / hybrid**: no encoder at runtime; the settings execute BM25 (see genuineness probe)

**Readings:**
- RRF k has no measurable effect at this scale.
- A fusion depth of 20 or more adds one query at Recall@3 (+0.014). That is within noise, and it was not adopted.
- Porter stemming does not help BM25.
- AND-mode BM25 behaves like the keyword tool: it retrieves nothing for natural-language questions.
