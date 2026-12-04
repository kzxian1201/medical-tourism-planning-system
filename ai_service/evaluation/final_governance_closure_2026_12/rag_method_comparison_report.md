# RAG retrieval-method comparison (2026-12-03)

**Execution mode:** OFFLINE, deterministic. 3 repeats per k, and the repeats were identical. There were no API calls and no model downloads.

| Item | Location |
|---|---|
| Runner | `rag_method_comparison/run_comparison.py` |
| Results | `rag_method_comparison/results/rag_method_comparison_2026-12-03.json` (sha256 `189ec978…5e3c10`) |
| Reproduce | `PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m ai_service.evaluation.final_governance_closure_2026_12.rag_method_comparison.run_comparison --date 2026-12-03` (exit code 0) |

**Scope:** retrieval only. Answer generation, faithfulness and citation correctness are **not** measured here. Answer-level checks are covered in `docs/engineering/research/2026-12-master-reliability-evaluation/06-*` and `07-*`.

## 1. What was compared and on what data

- **Corpus:** `final-eval-v1.0`.
  - 43 documents, split into 101 chunks.
  - Chunks sha256 `5332413a…`.
  - Ground truth sha256 `f51ccc35…`. It was hash-checked against its freeze record before the run.
- **Queries:** 41 in total (query set `final-eval-v1.0-queries`).
  - 36 are answerable or have conflicting evidence. They have 47 distinct relevant chunks.
  - 5 are unanswerable.
- **Query variants:**
  - `nl` is the natural-language question (primary).
  - `kw` is the short keyword query an agent sends to the tool (sensitivity check).
- **Provenance:** this is an evaluation-only, open-licence corpus. It is not the runtime knowledge base, and it is not synthetic.

  | Licence | Documents |
  |---|---|
  | CC BY 4.0 | 32 |
  | CC BY-SA 4.0 | 11 |

  | Publisher | Documents |
  |---|---|
  | data.gov.my | 28 |
  | Wikipedia | 11 |
  | World Bank | 4 |

  | Source verification status | Documents |
  |---|---|
  | VERIFIED | 32 |
  | PARTIAL | 11 |

  Restricted sources are not present: no KPJ or Gleneagles text appears in the corpus (checked by the runner).
- **Methods:** identical corpus, labels, preprocessing and k for every method. No parameter was tuned.

  | Method | What it is |
  |---|---|
  | A_R0 | The keyword baseline: the production keyword tool, unchanged |
  | B_BM25 | SQLite FTS5 `bm25()` with defaults k1=1.2, b=0.75 |
  | C_DENSE | `all-MiniLM-L6-v2` cosine similarity, exact search, local ONNX |
  | D_HYBRID | Reciprocal rank fusion of B and C (k_rrf=60, depth 10) |
  | D_RERANK | **NOT RUN**: no local cross-encoder is available, and none was downloaded |

- **Reuse:** the runner calls the frozen `final_eval_v1/rag/run_rag_benchmark.py` adapters and scorer unchanged. At k=3 it **reproduces the 1 Dec frozen results exactly** for all 4 methods, both variants and all 5 metrics.

## 2. Results: natural-language queries (primary)

| Method | P@3 | R@3 | MRR@3 | nDCG@3 | Hit@3 | Coverage@3 | Empty rate | Unanswerable: returned something | p50 / p95 / max ms |
|---|---|---|---|---|---|---|---|---|---|
| A_R0 keyword | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | **1.000** | 0.0 | 7.6 / 10.9 / 12.2 |
| B_BM25 | 0.324 | 0.821 | 0.796 | 0.785 | 0.889 | 0.766 | 0.000 | 1.0 | 0.26 / 0.35 / 0.56 |
| C_DENSE | 0.370 | 0.898 | 0.838 | 0.850 | 0.944 | 0.809 | 0.000 | 1.0 | 0.07 / 0.11 / 0.12 † |
| D_HYBRID | **0.380** | **0.922** | **0.931** | **0.918** | **0.972** | **0.851** | 0.000 | 1.0 | 0.35 / 0.55 / 0.74 |

| Method | P@5 | R@5 | MRR@5 | nDCG@5 | Hit@5 | Coverage@5 |
|---|---|---|---|---|---|---|
| A_R0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| B_BM25 | 0.222 | 0.880 | 0.803 | 0.816 | 0.917 | 0.851 |
| C_DENSE | 0.239 | 0.930 | 0.845 | 0.862 | 0.972 | 0.872 |
| D_HYBRID | **0.244** | **0.939** | **0.931** | **0.925** | **0.972** | **0.915** |

† The C_DENSE latency excludes query encoding, because the query vectors are precomputed. D_HYBRID's latency includes B, C and the fusion step. All latencies are in-process times over 41 queries, taking the median of 3 repeats.

## 3. Results: keyword queries (sensitivity)

| Method | R@3 | nDCG@3 | Hit@3 | Empty rate | R@5 | nDCG@5 | Coverage@5 |
|---|---|---|---|---|---|---|---|
| A_R0 | 0.838 | 0.813 | 0.889 | 0.056 | 0.838 | 0.805 | 0.766 |
| B_BM25 | 0.852 | 0.831 | 0.889 | 0.000 | 0.925 | 0.861 | 0.851 |
| C_DENSE | 0.764 | 0.750 | 0.833 | 0.000 | 0.837 | 0.782 | 0.851 |
| D_HYBRID | **0.871** | **0.863** | **0.917** | 0.000 | **0.953** | **0.899** | **0.915** |

## 4. Interpretation and trade-offs (not a single-metric winner)

- **Keyword baseline (A_R0):** it needs every query term to appear in the text. It therefore returns **nothing** for every natural-language question (empty rate 1.0). It is competitive only on short keyword queries, which is how agents call it. This is why the runtime default moved to BM25 (controlled execution, 2 Dec).
- **Hybrid (D):** it leads on every ranking metric for both query variants.
  - Measured with a bootstrap over queries (1 Dec run), hybrid minus BM25 on natural-language queries was:

    | Metric | Difference | 95% interval |
    |---|---|---|
    | nDCG@3 | +0.133 | [0.032, 0.241] |
    | Hit@3 | +0.083 | [0.000, 0.167] |

  - These are descriptive figures with n=36, not a significance claim.
  - It costs about 1.4× BM25's latency, plus query encoding. It also needs an embedding model and a vector index at runtime, which the runtime does not have today.
- **Dense (C):** better than BM25 on natural-language queries. It is the worst method on keyword queries (R@3 0.764), so it should not be used on its own for agent tool calls.
- **BM25 (B):** no model and no index service, sub-millisecond, and robust on both query variants. It is the best choice for the current runtime. Hybrid is the measured upgrade path if a local embedding model is accepted.
- **Abstention:** retrieval cannot abstain. B, C and D always return results for unanswerable queries ("returned something" = 1.0). Abstention has to happen at answer level, and the agent evaluation checks it. A_R0 returning nothing is *not* abstention: it returns nothing for answerable questions too.
- **Precision@k ceiling:** precision is bounded by the number of relevant chunks per query. Many queries have only 1–2 relevant chunks, so P@3 cannot approach 1. Compare methods with each other, not with 1.0.

## 5. Limitations

- The corpus is small: 41 queries and 101 chunks. One query is worth 0.028 Hit@3.
- The labels were written by the project author. They were checked by `verify_ground_truth.py`, but no independent human reviewer checked them.
- The reranker was not run, and no LLM-based context-relevance or faithfulness judgement was made.
- Latency is in-process on one Windows machine with no load and no network.
- The corpus is not the runtime knowledge base. These figures rank retrieval methods; they do not measure the quality of the production KB.
