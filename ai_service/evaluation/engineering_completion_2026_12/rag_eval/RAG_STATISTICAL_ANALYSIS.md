# Statistical analysis (2026-12-01)

**Run:** `results/rag-rigorous-20261201T150742Z.json`.
- **Unit:** the query, paired across strategies.
- **Sample:** n = 36 scorable queries with 58 relevance judgments. One query moves Hit@k by 0.028.
- **Category sizes:** 5–10.
- **Confidence intervals:** percentile bootstrap, B = 10,000, seed 20261201.
- **Hypothesis test:** one only, on the primary endpoint declared beforehand (Recall@3 on natural-language queries), as described in the next section.

## Primary endpoint: Recall@3, natural-language queries

Two-sided paired sign-flip permutation test (10,000 permutations), with Holm correction across the 6 pairs:

| Pair | Mean diff (a − b) [95% CI] | Wins/ties/losses (a) | Raw p | Holm p |
|---|---|---|---|---|
| keyword vs bm25 | -0.821 [-0.931, -0.699] | 0/4/32 | 0.0001 | 0.0006 |
| keyword vs dense_offline | -0.898 [-0.977, -0.801] | 0/2/34 | 0.0001 | 0.0006 |
| keyword vs hybrid_offline | -0.922 [-0.986, -0.838] | 0/1/35 | 0.0001 | 0.0006 |
| bm25 vs dense_offline | -0.077 [-0.194, +0.037] | 2/28/6 | 0.2148 | 0.4296 |
| bm25 vs hybrid_offline | -0.101 [-0.198, -0.017] | 0/31/5 | 0.0616 | 0.1848 |
| dense_offline vs hybrid_offline | -0.023 [-0.093, +0.032] | 1/33/2 | 0.7411 | 0.7411 |

**Interpretation:**
- **Established:** keyword < each ranked method on natural-language queries. Holm p = 0.0006 for every pair; keyword loses on 32–35 of 36 queries and never wins.
- **Not established:** any ordering among BM25, dense_offline and hybrid_offline.
  - Hybrid − BM25 Recall@3 = +0.10. Its bootstrap CI excludes 0 ([+0.017, +0.198]), with 5 wins, 31 ties and 0 losses. But the corrected permutation test gives p = 0.18. The evidence is **suggestive, not conclusive**: the difference rests on 5 queries.
  - Dense vs hybrid: 2 wins and 1 loss for hybrid, out of 36.
  - These ties are not equivalence either: the sample cannot rule out differences of about ±0.1.

## Paired differences (secondary, descriptive): mean diff [95% CI]; wins / ties / losses for the first strategy

### Natural-language queries

| Pair (a vs b) | recall@3 | recall@5 | mrr@10 | ndcg@5 | hit@3 |
|---|---|---|---|---|---|
| keyword vs bm25 | -0.821 [-0.931, -0.699]; 0/4/32 | -0.880 [-0.972, -0.770]; 0/3/33 | -0.814 [-0.910, -0.708]; 0/0/36 | -0.816 [-0.913, -0.710]; 0/3/33 | -0.889 [-0.972, -0.778]; 0/4/32 |
| keyword vs dense_offline | -0.898 [-0.977, -0.801]; 0/2/34 | -0.929 [-0.991, -0.850]; 0/1/35 | -0.849 [-0.933, -0.756]; 0/0/36 | -0.862 [-0.937, -0.776]; 0/1/35 | -0.944 [-1.000, -0.861]; 0/2/34 |
| keyword vs hybrid_offline | -0.922 [-0.986, -0.838]; 0/1/35 | -0.939 [-1.000, -0.861]; 0/1/35 | -0.934 [-0.986, -0.865]; 0/0/36 | -0.925 [-0.980, -0.855]; 0/1/35 | -0.972 [-1.000, -0.917]; 0/1/35 |
| bm25 vs dense_offline | -0.077 [-0.194, +0.037]; 2/28/6 | -0.050 [-0.139, +0.015]; 1/32/3 | -0.035 [-0.165, +0.096]; 6/22/8 | -0.046 [-0.164, +0.067]; 7/20/9 | -0.056 [-0.167, +0.056]; 1/32/3 |
| bm25 vs hybrid_offline | -0.101 [-0.198, -0.017]; 0/31/5 | -0.059 [-0.142, +0.000]; 0/33/3 | -0.120 [-0.222, -0.025]; 1/27/8 | -0.109 [-0.205, -0.023]; 1/26/9 | -0.083 [-0.167, +0.000]; 0/33/3 |
| dense_offline vs hybrid_offline | -0.023 [-0.093, +0.032]; 1/33/2 | -0.009 [-0.028, +0.000]; 0/35/1 | -0.085 [-0.164, -0.013]; 2/27/7 | -0.063 [-0.121, -0.010]; 3/25/8 | -0.028 [-0.083, +0.000]; 0/35/1 |

### Keyword-style queries

| Pair (a vs b) | recall@3 | recall@5 | mrr@10 | ndcg@5 | hit@3 |
|---|---|---|---|---|---|
| keyword vs bm25 | -0.014 [-0.125, +0.097]; 2/31/3 | -0.087 [-0.198, +0.025]; 1/29/6 | -0.032 [-0.129, +0.062]; 3/26/7 | -0.057 [-0.152, +0.037]; 3/24/9 | +0.000 [-0.111, +0.111]; 2/32/2 |
| keyword vs dense_offline | +0.074 [-0.097, +0.241]; 8/23/5 | +0.001 [-0.145, +0.148]; 5/25/6 | +0.017 [-0.116, +0.148]; 7/24/5 | +0.023 [-0.119, +0.164]; 10/18/8 | +0.056 [-0.083, +0.194]; 5/28/3 |
| keyword vs hybrid_offline | -0.032 [-0.167, +0.097]; 4/27/5 | -0.114 [-0.218, -0.031]; 0/30/6 | -0.074 [-0.192, +0.035]; 4/25/7 | -0.095 [-0.205, +0.004]; 7/19/10 | -0.028 [-0.139, +0.083]; 2/31/3 |
| bm25 vs dense_offline | +0.088 [-0.056, +0.236]; 7/26/3 | +0.088 [-0.028, +0.208]; 5/30/1 | +0.050 [-0.056, +0.163]; 7/23/6 | +0.080 [-0.031, +0.198]; 9/19/8 | +0.056 [-0.083, +0.194]; 4/30/2 |
| bm25 vs hybrid_offline | -0.018 [-0.153, +0.111]; 4/28/4 | -0.028 [-0.083, +0.000]; 0/35/1 | -0.042 [-0.136, +0.049]; 4/26/6 | -0.038 [-0.123, +0.038]; 6/22/8 | -0.028 [-0.167, +0.083]; 2/31/3 |
| dense_offline vs hybrid_offline | -0.106 [-0.208, -0.023]; 0/31/5 | -0.116 [-0.222, -0.028]; 0/31/5 | -0.091 [-0.182, -0.012]; 1/27/8 | -0.118 [-0.203, -0.042]; 1/24/11 | -0.083 [-0.194, +0.000]; 0/33/3 |

- On keyword-style queries no pair differs on Recall@3, except dense_offline < hybrid_offline (CI [−0.208, −0.023]).
- Keyword ≈ BM25 ≈ hybrid.

## Counts per strategy (nl): queries with no relevant chunk in the top k

| Strategy | @1 | @3 | @5 | @10 |
|---|---|---|---|---|
| keyword | 36 | 36 | 36 | 36 |
| bm25 | 10 | 4 | 3 | 0 |
| dense_offline | 9 | 2 | 1 | 0 |
| hybrid_offline | 4 | 1 | 1 | 0 |

## Cautions

- **Not independent:** two query pairs share a label set (FAC-10/TRV-06, TRN-01/TRN-02).
- **Possible authoring bias:** the queries were AI-authored from reading the chunks.
- **Secondary results:** no multiple-comparison control beyond the primary endpoint. A bootstrap CI that excludes 0 on a secondary metric is reported as a descriptive difference, not a significant one.
- **Small subgroups:** per-category and per-class numbers (n = 4 to 32) carry very wide uncertainty and are not compared statistically.
