# 05 — RAG evaluation

**Full report:** `ai_service/evaluation/final_governance_closure_2026_12/rag_method_comparison_report.md`.
**Results:** `…/rag_method_comparison/results/rag_method_comparison_2026-12-03.json`.

**Labels:** TESTED OFFLINE (measured, deterministic). Retrieval only.

| Field | Value |
|---|---|
| Experiment | `rag_method_comparison` v1.0.0. It re-runs the frozen `final_eval_v1` benchmark at k=3 and k=5 |
| Mode / date | OFFLINE, 2026-12-03; 3 repeats, identical |
| Dataset | `final-eval-v1.0`: 43 documents, 101 chunks, 41 queries (36 answerable or conflicting, 5 unanswerable). Ground truth hash-checked against its freeze |
| Data rights | Evaluation-only, open-licence: 32 documents CC BY 4.0, 11 CC BY-SA 4.0. Publishers: data.gov.my, Wikipedia, World Bank. Not synthetic. No KPJ or Gleneagles text (checked by the runner). Not the runtime KB |
| Methods | A_R0 keyword (production tool), B_BM25 (FTS5), C_DENSE (`all-MiniLM-L6-v2`, local ONNX), D_HYBRID (RRF). D_RERANK **NOT RUN**: no local reranker |
| Reproduction | The k=3 results equal the 1 Dec frozen results for all 4 methods × 2 query variants × 5 metrics |

## Headline (natural-language queries, k=3)

| Method | P@3 | R@3 | MRR | nDCG@3 | Coverage@3 | Empty rate | p50 ms |
|---|---|---|---|---|---|---|---|
| A_R0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 7.6 |
| B_BM25 | 0.324 | 0.821 | 0.796 | 0.785 | 0.766 | 0 | 0.26 |
| C_DENSE | 0.370 | 0.898 | 0.838 | 0.850 | 0.809 | 0 | 0.07 † |
| D_HYBRID | 0.380 | 0.922 | 0.931 | 0.918 | 0.851 | 0 | 0.35 |

† Query encoding excluded.

## Trade-offs

**Hybrid leads every ranking metric** on both query variants, and at k=5 as well:
- R@5: natural-language 0.939, keyword 0.953.
- Hybrid minus BM25, nDCG@3 on natural-language queries: +0.133, bootstrap 95% CI [0.032, 0.241], n=36. Descriptive only.

**What hybrid costs:**
- an embedding model and a vector index at runtime (the runtime has neither);
- about 1.4× BM25's latency, plus query encoding.

**BM25** is the right runtime default: no model, sub-millisecond, robust on both variants. **Dense alone** is weakest on agent-style keyword queries (R@3 0.764). **The keyword baseline** returns nothing for natural-language questions.

**Retrieval cannot abstain:** B, C and D return results for all 5 unanswerable queries. Abstention is an answer-level property, covered in doc 06 (AG-11) and doc 07.

## Not measured here

- context relevance or faithfulness via an LLM judge (needs live calls);
- citation correctness at answer level;
- reranking.
