# 05A — RAG Method Evaluation (which retrieval method?)

**Label: SYNTHETIC / OFFLINE / RETRIEVAL-ONLY.** The corpus is 52 author-written, **fictional** records. The queries and labels were written by the same author. These numbers say nothing about performance on real Malaysian medical data.

**Decision: NO WINNER / NOT CONCLUSIVE.** The runtime keeps the existing method (R0: keyword lookup with the reviewed alias table and deterministic tie-break, H-2).

## 1. Setup (identical for every method)

| Item | Value |
|---|---|
| Runner | `python -m ai_service.evaluation.rag_method_v2.run_rag_method_eval_v2 --out artifacts/assessment-20261128/eval/rag_method_v2_2026-11-28_synthetic.json` (3 repeats) |
| Corpus | `rag_method_v2/corpus_v2.json`, logical hash prefix `4fd16b342c51` (52 fictional records) |
| Queries | `queries_v2.json`, hash prefix `70707f653988`: 98 cases: 81 answerable and 17 no-answer controls. 16 cases have a labelled hard negative. |
| Ground truth | Entity-level labels by the method author (`pending_owner_review`). Not independent qrels |
| Filtering | The same category filter for every method |
| Resources | Standard library, SQLite FTS5 and numpy. No model, embedding service, network or new package |
| Determinism | "repeats identical: True" (3/3) |

| Method | Definition |
|---|---|
| R0 | The production `medical_knowledge_base` tool, unchanged, on a temp SQLite copy (every query word must occur; top 3) |
| S1 | Keyword / BM25 (FTS5, unicode61, words OR-ed) |
| S2 | BM25 on a trigram index (spelling variants) |
| V1 | Sparse vector: TF-IDF over character 3–5-grams, cosine. **Not** a neural dense embedding (none is installed) |
| H1 | Hybrid: reciprocal rank fusion of S1 and V1 (k = 60) |
| H2 | Hybrid: RRF of S1 and S2 |
| X1 | Hybrid + cross-encoder reranking: **NOT EXECUTED** (no local reranker; it would be a new dependency, not authorised) |

## 2. Results (run of record 2026-11-28)

| Method | R@1 | R@3 | R@5 | MRR | nDCG@5 | P@3 | No-answer controls returning nothing (of 17) ↑ | Hard negative in top 3 (of 16 hard-negative cases) ↓ | Median latency ms (n = 98) |
|---|---|---|---|---|---|---|---|---|---|
| R0 (runtime) | 0.359 | 0.392 | 0.392 | 0.395 | 0.389 | 0.161 | **14** | **2** | 7.546 |
| S1 | 0.803 | 0.874 | 0.876 | 0.870 | 0.867 | 0.337 | 5 | 13 | 0.111 |
| S2 | 0.791 | 0.867 | 0.876 | 0.864 | 0.863 | 0.333 | 4 | 14 | **0.087** |
| V1 | 0.779 | 0.867 | **0.926** | 0.872 | 0.880 | 0.333 | 0 | 15 | 0.419 |
| H1 | **0.803** | **0.892** | **0.926** | **0.889** | **0.894** | **0.342** | 0 | 15 | 0.572 |
| H2 | 0.803 | 0.874 | 0.876 | 0.870 | 0.868 | 0.337 | 4 | 14 | 0.229 |

Paired bootstrap on R@3 (descriptive; no significance claimed):

| Comparison | Mean difference | 95% CI |
|---|---|---|
| S1 − R0 | +0.4815 | [0.3704, 0.5926] |
| H1 − R0 | +0.5000 | [0.3951, 0.6049] |
| H1 − S1 | +0.0185 | [−0.0123, 0.0617] |
| V1 − S1 | −0.0062 | [−0.0556, 0.0432] |
| H1 − V1 | +0.0247 | [0.0000, 0.0617] |

**Reproducibility:** R0 R@3 = 0.392 is the same as the 26 Nov re-run (X02, 0.3920). The 23 Nov historical value (0.3796) differs because the H-2 alias and tie-break change of 25 Nov touched R0 (that code-hash change is recorded in the output). The S1, S2, V1, H1 and H2 rows match the historical run.

### Top-K vs Top-N

- **K** (retrieved): measured at K = 1, 3 and 5 above. The runtime uses K = 3.
- **N** (passed on after reranking): **not applicable**. No reranking stage exists, and X1 was not executed. No Top-N claim is made.

## 3. Method-selection decision

| Item | Decision |
|---|---|
| Selected method | **None** for a runtime change. The runtime stays on **R0** |
| Why | (1) The evidence is synthetic and single-author, and the formal E1 entry criteria E1-a/b/c/d/f are unmet (`final-internal-execution-closure-20261126/06`). (2) The best mean-recall method (H1) is not separable from S1: the CI includes 0. (3) There is a safety trade-off. Higher-recall methods **never abstain** on controls (0/17) and put a labelled hard negative in the top 3 for 15 of the 16 hard-negative cases. R0 abstains on 14/17. For medical facts a wrong confident match is worse than "not in the knowledge base". |
| Alternatives rejected | H1 and V1 (no abstention; 5× S1 latency). S2 and H2 (no gain over S1). X1 (not executable without a new dependency). |
| Benefit if S1 or H1 were adopted | About +0.48–0.50 R@3 over R0 on this synthetic set |
| Extra cost | Median latency: H1 0.57 ms, S1 0.11 ms, R0 7.5 ms (R0 runs the production tool on a temporary SQLite copy). There is no model or token cost for any method. Peak Python heap is 29 MB for the whole run. |
| Remaining limitations | Fictional corpus; author labels; 81 answerable queries; no passage-level real corpus (0 rights-cleared passages); a sparse (not neural) vector method |
| Representative of real business data? | **No** |

**Recommended next step (owner decision):** run formal E1 (`rag_eval_v3/e1_passage`) once a rights-cleared corpus and independent qrels exist. Any adopted method must keep an abstention threshold so that controls are not answered.
