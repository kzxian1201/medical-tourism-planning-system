# RAG method comparison: final_eval_v1 (2026-12-01)

**Result kind.** Retrieval was MEASURED. Answer quality was NOT MEASURED, because no LLM was run.

**Raw result.** `rag/results/rag_benchmark_2026-12-01T091358Z.json` holds the per-query rankings, aggregates, latency and bootstrap results. The tables below are copied from `../tables.md`, which `summarize.py` generates from that file.

## 1. Setup

| Item | Value |
|---|---|
| Corpus | 101 chunks / 43 documents (`dataset/chunks.jsonl`, sha256 `5332413a…be1378`) |
| Queries | 41 (`dataset/ground_truth.json`, sha256 `f51ccc35…c488`, frozen 2026-12-01T09:10:07Z before any run). Retrieval metrics use the 36 answerable or conflict queries; the 5 unanswerable queries are reported separately |
| Top-k | 3 for every method. Candidate depth is 10 for B and C, and fusion uses those depth-10 lists |
| Category | One constant category for all chunks, so no method gets category routing |
| Indexed text | Title + chunk text, identical for every method |
| Tuning | None. All parameters are library or literature defaults fixed before the run |
| Repeats | 3. The three rankings were identical (`repeats_identical: true`) |
| Query variants | **nl**: the natural-language question (primary). **kw**: a short keyword query of the kind an agent sends to the tool (sensitivity). Every method sees the same variant |

### Methods

- **A_R0: existing GoWell MY retrieval.** This is `medical_knowledge_base` exactly as it ships, run on a temporary SQLite copy of the corpus. The query is split on whitespace and case-folded, and after the reviewed alias step **every** term must occur as a substring of name + `str(data)` + entity id. Matches are ranked by matched-term count, then name relevance, then name, then id; the top 3 are returned. There is no scoring by term rarity and no stemming, and punctuation stays attached to terms ("2024?" ≠ "2024").
- **B_BM25.** SQLite FTS5 `bm25()` with FTS5 defaults (k1 = 1.2, b = 0.75) and the `unicode61 remove_diacritics 2` tokenizer. Query words `[0-9a-z]+` are OR-ed, with no stop-word list and no stemming. Adapter: `rag_method_v2.Lexical`, reused unchanged.
- **C_DENSE.** `sentence-transformers/all-MiniLM-L6-v2` (Apache-2.0), ONNX export from a local cache, sha256 recorded. It produces 384 dimensions using attention-masked mean pooling and L2 normalisation. Similarity is cosine with exact brute-force search. Input is truncated at 256 word pieces, which affected 7 chunks; their ids are listed in `embeddings/minilm_l6_v2.meta.json`. It runs in an isolated venv outside the repository (onnxruntime 1.20.1, tokenizers 0.21.0, numpy 2.2.1). No network was used.
- **D_HYBRID.** Reciprocal Rank Fusion of the B and C top-10 lists, k_rrf = 60, ties broken by chunk id.
- **D_RERANK (optional).** **NOT RUN.** No local cross-encoder model was available, and downloading one was not done.

### Metric definitions

All metrics are macro-averaged over the queries with a non-empty relevant set R.

| Metric | Definition |
|---|---|
| Recall@3 | \|R ∩ top3\| / \|R\| |
| Recall@3 (capped) | \|R ∩ top3\| / min(\|R\|, 3). SVC-05 has 17 relevant chunks, so plain recall cannot exceed 3/17 for it |
| Precision@3 | \|R ∩ top3\| / 3, so returning fewer than 3 chunks is not rewarded. **The best achievable macro P@3 on this set is 0.407**, because most queries have a single relevant chunk |
| MRR@3 | 1 / rank of the first relevant chunk in the top 3 |
| nDCG@3 | Binary gains; the ideal has min(\|R\|, 3) relevant chunks at the top |
| Hit@3 | 1 if any relevant chunk is in the top 3 |
| Doc-Hit@3 | Hit@3 at document level (any chunk of a relevant document) |

Micro precision and recall are also stored in the result file. Duplicate chunk ids are de-duplicated, keeping the first rank; none occurred. Queries without ground truth do not exist: every query has labels or is explicitly unanswerable.

## 2. Results

### Natural-language queries (primary), n = 36

| Method | Recall@3 | Recall@3 (capped) | Precision@3 | MRR@3 | nDCG@3 | Hit@3 | Doc-Hit@3 | P50 ms | P95 ms |
|---|---|---|---|---|---|---|---|---|---|
| A_R0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 11.172 | 12.659 |
| B_BM25 | 0.821 | 0.829 | 0.324 | 0.796 | 0.784 | 0.889 | 0.917 | 0.685 | 0.982 |
| C_DENSE | 0.898 | 0.921 | 0.370 | 0.838 | 0.850 | 0.944 | 1.000 | 0.182 | 0.221 |
| D_HYBRID | **0.922** | **0.944** | **0.380** | **0.931** | **0.918** | **0.972** | 1.000 | 0.879 | 1.230 |

### Keyword queries (sensitivity), n = 36

| Method | Recall@3 | Recall@3 (capped) | Precision@3 | MRR@3 | nDCG@3 | Hit@3 | Doc-Hit@3 | P50 ms | P95 ms |
|---|---|---|---|---|---|---|---|---|---|
| A_R0 | 0.838 | 0.861 | 0.352 | 0.815 | 0.812 | 0.889 | 0.917 | 9.824 | 11.756 |
| B_BM25 | 0.852 | 0.875 | 0.361 | 0.829 | 0.831 | 0.889 | 0.917 | 0.274 | 0.415 |
| C_DENSE | 0.764 | 0.787 | 0.315 | 0.773 | 0.750 | 0.833 | 0.917 | 0.173 | 0.209 |
| D_HYBRID | **0.871** | **0.893** | 0.361 | **0.875** | **0.863** | **0.917** | 1.000 | 0.482 | 0.703 |

### Paired differences vs B_BM25

These are bootstrap 95% CIs over queries (2,000 resamples, seed 20261201). They are descriptive only, and no significance is claimed.

| Variant | Comparison | Hit@3 diff [95% CI] | nDCG@3 diff [95% CI] |
|---|---|---|---|
| nl | A_R0 − BM25 | −0.889 [−0.972, −0.778] | −0.784 [−0.895, −0.671] |
| nl | DENSE − BM25 | +0.056 [−0.056, +0.167] | +0.065 [−0.077, +0.205] |
| nl | HYBRID − BM25 | +0.083 [+0.000, +0.167] | +0.133 [+0.032, +0.240] |
| kw | A_R0 − BM25 | +0.000 [−0.111, +0.111] | −0.019 [−0.116, +0.080] |
| kw | DENSE − BM25 | −0.056 [−0.194, +0.083] | −0.081 [−0.219, +0.048] |
| kw | HYBRID − BM25 | +0.028 [−0.083, +0.167] | +0.031 [−0.086, +0.146] |

### Unanswerable and out-of-scope queries (n = 5)

| Method | Returned anything (nl) | Returned anything (kw) |
|---|---|---|
| A_R0 | 0/5 | 0/5 |
| B_BM25 / C_DENSE / D_HYBRID | 5/5 | 5/5 |

BM25, dense and hybrid always return k chunks when any term or vector matches, so returning something says nothing about answerability. Abstention has to be an answer-level decision, and that layer was not evaluated here. A_R0 returning nothing is a usable "no evidence" signal, but it is not abstention correctness: the same strictness also produced false empties on answerable keyword queries (TRN-03).

Results by category are in `../tables.md`. On the nl queries, hybrid has Hit@3 = 1.000 in every category except transport/logistics, where it scores 0.857.

## 3. Retrieval errors

| Query | Method(s) | What happened | Cause |
|---|---|---|---|
| All 36 nl queries | A_R0 | Nothing returned | The strict all-terms substring AND fails on any natural-language question: stop words, punctuation ("2024?") and words absent from the chunk all veto the match |
| TRN-04 (KLIA Transit hours and frequency) | **all four methods**, both variants | The relevant chunk `WIKI-KLIATRANSIT#c3` was never in the top 3. The KLIA Ekspres operations chunk (a different service, with a 20-minute frequency) was ranked first | Chunking: the operations paragraph was packed into a chunk dominated by accident and suspension text. This is a **corpus/chunking defect, not a method defect**, and a smaller or section-aligned chunk would likely fix it (not tested) |
| TRN-02 kw "KLIA Ekspres fare" | A_R0, B_BM25 | Top 1 was `KLIAEKSPRES#c2`, which contains "fare of RM2" for inter-terminal travel, instead of #c5 with "costs RM55" | A lexical hard negative. An answer built from the top chunk would give a **wrong price**; the dense and hybrid methods ranked #c5 first |
| TRN-03 kw "KLIA distance Kuala Lumpur" | A_R0 | Nothing returned | Vocabulary mismatch: the chunk says "45 km … south", and "distance" does not occur |
| FAC-04, SVC-01 (national totals) | B_BM25 (nl and kw) | State chunks were ranked above the national chunk | Term repetition across 16 near-identical state chunks; BM25 has no notion of "national" |
| SVC-04 nl (bed counting method) | B_BM25 | Arrivals chunks were ranked first | The question's wording shares words such as "year" and "figures" with unrelated chunks |
| TRV-06 / FAC-06 | C_DENSE (and hybrid on kw) | Other Kuala Lumpur Hospital chunks outranked the one specific chunk | Dense similarity is topic-level; one article's chunks are near-duplicates in embedding space |
| Conflict questions | all | Recall@3 on the 4 conflict queries (nl): BM25 0.625, dense 0.792, hybrid 0.750, R0 0 | Retrieving **every** side of a conflict within k = 3 is harder than retrieving one supporting chunk |

## 4. RAG answer evaluation (§5.4 of the directive)

| Metric | Status |
|---|---|
| Context Precision / Context Recall | NOT RUN as RAGAS-style LLM metrics. The retrieval Precision@3 and Recall@3 above are measured |
| Faithfulness, Answer Correctness, Citation Accuracy, Unsupported Claim Rate, Abstention Correctness | **NOT RUN.** No LLM call was authorised, so no answers were generated and no LLM-as-judge was used. There was no human answer review either, because there were no answers to review |

Retrieval metrics above must not be read as answer quality.

## 5. Recommendation

Based only on these measurements, on this corpus:

1. **The existing keyword tool (A_R0) stays competitive only in the way it is actually used.** An agent sends it short keyword queries, and on those its Hit@3 is 0.889, the same as BM25. It is also the only method that returns nothing for the 5 unanswerable queries. On natural-language questions it retrieves nothing, so it must never receive raw user text. That matches how the planner uses it today.
2. **Hybrid (BM25 + MiniLM, RRF) scored highest on both variants.** Its only clear lead is over BM25 on nl queries: nDCG@3 +0.133 with CI [+0.032, +0.240]. On keyword queries its lead over BM25 and over R0 is inside the noise for n = 36.
3. **No method is declared the winner for production.** Adopting hybrid would also need two things that were not measured: an evidence-sufficiency threshold, because hybrid always returns 3 chunks, and an answer-level evaluation.
4. **Fix chunking before changing the method.** The TRN-04 failure affects every method equally.

The runtime retrieval code was **not changed** by this evaluation.

## 6. Limitations

- **Labels.** The labels are author labels, checked mechanically (G1–G6), with human verification pending.
- **Sample size.** There are 36 scored queries on a 101-chunk corpus, so differences of a few queries change the ranking.
- **Single run.** There is one corpus and one chunking configuration; chunk size was not studied as a variable.
- **Dense input.** Dense embeddings truncate 7 long chunks.
- **Latency scope.** Latency is in-process on one laptop. C_DENSE latency excludes query encoding, which is recorded separately: nl P50 12.366 ms and P95 16.711 ms, n = 41. D_HYBRID latency is fusion plus B plus C.
- **Language.** All text and queries are in English; Malay queries were not tested.
