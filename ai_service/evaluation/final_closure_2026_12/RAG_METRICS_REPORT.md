# Offline RAG metrics: K sweep (2026-12-01)

**What was measured.** Retrieval only. The generation metrics are in LIVE_LLM_EVALUATION_REPORT.md.

**Raw data.**
- `rag/results/rag_ksweep_2026-12-01T*.json`: per-query rankings to depth 10, scores and aggregates.
- `rag_metrics_results.json`: aggregates plus a consistency check.

**Setup.** Same corpus (101 chunks), ground truth (41 queries; the 36 with labels are scored), adapters and configuration as the final_eval_v1 benchmark. Nothing was changed or tuned.

**Consistency check.** The K = 3 values reproduce the earlier benchmark exactly for all four methods (for example hybrid nl Hit@3 0.9722 = 0.9722).

**Reranking.** NOT RUN. No reranker exists in the repository, and adding one is a possible future experiment.

**A_R0.** The production tool returns at most 3 results (`TOP_K = 3`), so its @5 and @10 values equal its @3 values.

## Natural-language queries (primary), n = 36

| Method | K | Recall | Precision | MRR | nDCG | Hit | Context words (mean) |
|---|---|---|---|---|---|---|---|
| A_R0 | 1 / 3 / 5 / 10 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| B_BM25 | 1 | 0.662 | 0.722 | 0.722 | 0.722 | 0.722 | 114 |
| B_BM25 | 3 | 0.821 | 0.324 | 0.796 | 0.784 | 0.889 | 349 |
| B_BM25 | 5 | 0.880 | 0.222 | 0.803 | 0.816 | 0.917 | 572 |
| B_BM25 | 10 | 0.985 | 0.136 | 0.814 | 0.854 | 1.000 | 1141 |
| C_DENSE | 1 | 0.664 | 0.750 | 0.750 | 0.750 | 0.750 | 105 |
| C_DENSE | 3 | 0.898 | 0.370 | 0.838 | 0.850 | 0.944 | 333 |
| C_DENSE | 5 | 0.929 | 0.239 | 0.845 | 0.862 | 0.972 | 547 |
| C_DENSE | 10 | 0.973 | 0.136 | 0.849 | 0.874 | 1.000 | 1087 |
| D_HYBRID | 1 | 0.789 | 0.889 | 0.889 | 0.889 | 0.889 | 114 |
| D_HYBRID | 3 | 0.922 | 0.380 | 0.931 | 0.918 | 0.972 | 335 |
| D_HYBRID | 5 | 0.939 | 0.244 | 0.931 | 0.925 | 0.972 | 554 |
| D_HYBRID | 10 | 0.971 | 0.133 | 0.934 | 0.930 | 1.000 | 1126 |

## Keyword queries (sensitivity), n = 36

| Method | K | Recall | Precision | MRR | nDCG | Hit | Context words |
|---|---|---|---|---|---|---|---|
| A_R0 | 1 | 0.650 | 0.750 | 0.750 | 0.750 | 0.750 | 112 |
| A_R0 | 3 (= 5 = 10) | 0.838 | 0.352 | 0.815 | 0.812 | 0.889 | 170 |
| B_BM25 | 3 / 5 / 10 | 0.852 / 0.925 / 0.989 | 0.361 / 0.244 / 0.142 | 0.829 / 0.841 / 0.847 | 0.831 / 0.861 / 0.878 | 0.889 / 0.944 / 1.000 | 343 / 542 / 1063 |
| C_DENSE | 3 / 5 / 10 | 0.764 / 0.837 / 0.945 | 0.315 / 0.217 / 0.133 | 0.773 / 0.787 / 0.797 | 0.750 / 0.781 / 0.815 | 0.833 / 0.889 / 0.972 | 341 / 552 / 1137 |
| D_HYBRID | 3 / 5 / 10 | 0.871 / 0.953 / 0.961 | 0.361 / 0.250 / 0.139 | 0.875 / 0.889 / 0.889 | 0.863 / 0.899 / 0.899 | 0.917 / 0.972 / 0.972 | 329 / 541 / 1090 |

## Analysis

- **Moving from K = 3 to K = 5.**
  - Hybrid recall rises 0.922 → 0.939 on nl and 0.871 → 0.953 on kw.
  - Precision falls about a third (0.380 → 0.244 on nl).
  - Context grows about 1.65× (335 → 554 words).
- **Moving to K = 10.** Context doubles again for at most +0.03 recall with hybrid. On nl, BM25 and dense only reach Hit = 1.000 at K = 10.
- **Ranking quality.** MRR and nDCG change very little beyond K = 3 (hybrid MRR 0.931 → 0.934): the first relevant chunk is usually already in the top 3.
- **Per category (nl, hybrid).** Hit@3 = Hit@5 = 1.000 in every category except transport/logistics, which scores 0.857. That gap is the TRN-04 chunking defect, which K does not fix.
- **Precision ceiling.** The best achievable macro Precision@3 is 0.407, because most queries have one relevant chunk. Low precision at higher K is therefore mostly structural.
- **Score gap as an abstention signal (dense top-1 cosine, nl).**
  - Unanswerable top-1 scores range 0.225–0.781.
  - Answerable top-1 scores range 0.593–0.840.
  - A threshold at the highest unanswerable score would drop 24 of 36 answerable queries.
  - So on this corpus **a score threshold cannot separate unanswerable questions**, and abstention has to be decided at answer level.
  - This is descriptive only, from 5 unanswerable queries.
- **Live check of N** (part L-B, 10 queries). N = 3 / 5 / 8 chunks given to the model matched key facts 9/10, 7/7 and 8/9 respectively, at a mean of 938, 1,450 and 2,126 input tokens. N = 5 had 3 provider errors (503) on that subset, so its n is 7.
- **Recommendation.** Within this corpus, K = 5 with hybrid is the measured sweet spot: recall gains with a moderate context cost. This is not a universal claim, and n = 36.
