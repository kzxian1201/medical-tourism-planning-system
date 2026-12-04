# 04 — RAG method comparison, consolidated (2026-12-04)

## Sources

- **Frozen runner:** `rag_ablation/run_ablation.py`, sha256 `47078461…`. Methods and fairness conditions are in the previous package, doc 02.
- **This sprint's re-run with cross-encoder scores:** `final_data_governance_closure_2026_12/cross_encoder/results/rag_ablation_2026-12-04-ce.json`.
- **Reproducibility check:** every result outside the cross-encoder and latency fields is **identical** to `rag_ablation_2026-12-04.json`. BM25, DENSE and HYBRID reproduce the frozen top-10 lists 41/41.

**Scope:**
- The corpus is the `final_eval_v1` open-licence corpus: 101 chunks, 41 queries, 36 of them answerable.
- Relevance labels are binary and author-written, with no independent review.
- **This benchmark says nothing about performance on the runtime provider data.** That data is currently quarantined in full (doc 03).

## Natural-language queries (n = 36)

| Method | P@3 | R@3 | MRR@3 | nDCG@3 | nDCG@5 | R@5 | R@10 | R@20 | R@50 |
|---|---|---|---|---|---|---|---|---|---|
| Production keyword (KW_R0, strict AND) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | n/a | n/a | n/a | n/a |
| Exact token overlap | 0.333 | 0.811 | 0.764 | 0.758 | 0.766 | 0.828 | 0.933 | 0.998 | 1.000 |
| TF-IDF | 0.343 | 0.863 | 0.810 | 0.809 | 0.821 | 0.892 | 0.914 | 0.980 | 1.000 |
| BM25 (runtime) | 0.324 | 0.821 | 0.796 | 0.785 | 0.816 | 0.880 | 0.985 | 0.997 | 1.000 |
| Dense (bi-encoder) | 0.370 | 0.898 | 0.838 | 0.850 | 0.862 | 0.930 | 0.973 | 0.998 | 1.000 |
| Hybrid (RRF k=60) | 0.380 | 0.922 | 0.931 | 0.918 | 0.925 | 0.936 | 0.971 | 0.998 | 1.000 |
| **BM25 → Cross-Encoder (top 10)** | **0.398** | **0.949** | **0.940** | **0.944** | **0.956** | 0.980* | — | — | — |
| Dense → Cross-Encoder (top 10) | 0.389 | 0.936 | 0.940 | 0.933 | 0.945 | 0.967* | — | — | — |
| Hybrid → Cross-Encoder (top 10) | 0.389 | 0.936 | 0.940 | 0.933 | 0.945 | 0.967* | — | — | — |

\* For reranked rows, R@5 is the recall of the reranked top 5 (`ce_analysis_2026-12-04.json`). It is not candidate recall.

P@3 has a ceiling of 0.407, because 30 of the 36 queries have a single relevant chunk.

## Keyword-style (agent-generated) queries, nDCG@3

| KW_R0 | Overlap | TF-IDF | BM25 | Dense | Hybrid | BM25→CE@10 | Dense→CE@10 | Hybrid→CE@10 |
|---|---|---|---|---|---|---|---|---|
| 0.813 | 0.826 | 0.803 | 0.831 | 0.750 | 0.863 | **0.931** | 0.906 | 0.913 |

## 1. Why the production keyword strategy scores zero on natural language

The production keyword strategy requires every whitespace-split query term to occur as a substring of the record (strict AND). Natural-language questions carry function words that no chunk contains, such as *how*, *many*, *did* and *which*.

**Measured:** for 0 of 36 natural-language queries does any relevant chunk satisfy the AND. Of 273 failing terms:
- 220 are words absent from the chunk;
- **53 have punctuation attached**, for example `2024?` or `established?`. `str.split()` keeps the `?`, so the word is present but the term is not.

This is the design meeting the wrong query type, not an index, metric or label defect. On the short keyword queries an agent sends, the same tool scores 0.813.

## 2. Lexical methods compared fairly

- Same corpus, same indexed text, same metric code, no tuning.
- Exact overlap (0.758), TF-IDF (0.809) and BM25 (0.785) are close on natural language.
- BM25 has the best deep candidate recall among them: R@10 0.985.
- On keyword-style queries BM25 is the best lexical method (0.831).

## 3. Dense and Hybrid

- **Dense** gains on paraphrase: natural-language nDCG@3 0.850. It is weakest on short keyword queries (0.750).
- **Hybrid** (RRF of BM25 and Dense) is the best first stage on both query types.

## 4. Is Hybrid's advantage statistically meaningful?

Paired comparison on per-query nDCG@3, n = 36. Bootstrap uses 10,000 resamples with seed 20261204. The sign test is exact and drops ties.

| Comparison | Query type | Mean diff | 95% CI | Sign test (better/worse, p) | Meaningful? |
|---|---|---|---|---|---|
| Hybrid vs BM25 | natural language | +0.133 | [0.039, 0.243] | 8/1, p = 0.039 | **Yes** |
| Hybrid vs BM25 | keyword | +0.031 | [−0.081, 0.149] | 8/6, p = 0.79 | **No** (within noise) |

## 5. Cross-Encoder results

Full detail is in doc 05.
- The cross-encoder lifts every first stage.
- The only significant gains are over the weaker first stages: BM25 on natural language, and Dense on keyword queries.
- Over Hybrid it is not significant on either query type.

## 6. Candidate-recall limitation

A reranker can only reorder what the first stage returned.
- At top 10, BM25's candidate recall is 0.985 (natural language) and Hybrid's is 0.971. So 1.5–2.9% of relevant chunks are unreachable by any reranker at that depth.
- The oracle ceiling at top 10 is 1.000 for BM25 and 0.989 for Hybrid.
- Deeper candidate lists (20, 50) did **not** improve cross-encoder results; natural-language nDCG@3 drifted down from 0.944 to 0.933. More distractors outweighed the extra recall.

## 7. Implementation status by role

| Role | Strategy |
|---|---|
| Current implementation | BM25 top 3 (`kb_retrieval.DEFAULT_STRATEGY`); keyword is the explicit override. Applied only to runtime-eligible records, of which there are 0 today. |
| Evaluation winner (single stage) | Hybrid, significant on natural language only. |
| Evaluation winner (two stage) | BM25 → Cross-Encoder top 10. Highest nDCG@3, but not significantly above Hybrid. |
| Recommended future architecture | BM25, or Hybrid with a local encoder, then an optional cross-encoder at top 10. Adopt only once a rights-cleared runtime corpus exists, re-evaluated on that corpus, and within a latency budget (doc 06). |
| Implemented and tested runtime behaviour | BM25, unchanged in this sprint. Exclusion and the no-substitution rule are tested for all four strategies. |
