# 02 — RAG retrieval method comparison (2026-12-04)

**Evidence class:**
- LOCAL_MODEL_EVALUATION for DENSE and HYBRID, using precomputed all-MiniLM-L6-v2 vectors.
- Deterministic local computation for the lexical methods.
- No API calls, no downloads, no tuning.

**Runner:** `ai_service/evaluation/final_engineering_completion_2026_12/rag_ablation/run_ablation.py`
**Result:** `.../rag_ablation/results/rag_ablation_2026-12-04.json`
**Tests:** `test_rag_ablation_20261204.py`

```
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= .venv/Scripts/python.exe -m \
  ai_service.evaluation.final_engineering_completion_2026_12.rag_ablation.run_ablation --date 2026-12-04 --write-candidates
```

## 1. Fairness conditions (all held)

| Condition | How it is enforced |
|---|---|
| Same corpus | `final_eval_v1/dataset/chunks.jsonl`: 101 chunks, 43 open-licence documents. The embeddings' recorded corpus hash is checked. |
| Same queries and labels | 41 queries: 36 with ≥1 relevant chunk, 5 unanswerable. `ground_truth.json` is hash-checked against its freeze record. |
| Same filtering | One category; every method sees all 101 chunks. |
| Same indexed text | Chunk title + text for every method. R0 sees name = title and data = {text}. |
| Same metric code | One `final_metrics` function for every method. |
| Same implementations as the runtime | BM25, DENSE and HYBRID call the runtime functions `kb_retrieval.bm25_rank` / `dense_rank` / `rrf`. They reproduce the frozen benchmark's top-10 lists **41/41** for each method. |
| No tuning | FTS5 defaults (k1 = 1.2, b = 0.75); RRF k = 60; TF-IDF is the scikit-learn default formulation. No parameter was chosen after seeing results. |

**Unavoidable difference:** the production keyword tool (KW_R0) returns its top 3 only. Its deeper candidate recall is therefore *not applicable*, and it is never reported as 0.

**Relevance labels:**
- Binary.
- Written by the project author; not independently reviewed.
- No graded relevance is claimed. nDCG uses binary gains.

## 2. Methods

| Id | Definition |
|---|---|
| KW_R0 | The production keyword tool, unchanged. A chunk qualifies only if *every* whitespace-split, case-folded query term is a **substring** of name + `str(data)` + id. Ranked by matched terms, then name relevance, then name, then id. Top 3. |
| KW_OVERLAP | Exact keyword matching on normalised tokens: `[0-9a-z]+` after case folding. A chunk matches if it shares ≥1 whole token with the query. Score = number of distinct query tokens matched; ties by id. No stop-words, no stemming. |
| TFIDF | Word unigrams. tf = raw count. idf = ln((1+N)/(1+df)) + 1. L2-normalised cosine. Implemented in numpy; scikit-learn is not installed and was not added. |
| BM25 | SQLite FTS5 `bm25()`, unicode61 tokenizer with diacritics removed, query words OR-ed. This is the runtime function. |
| DENSE | all-MiniLM-L6-v2 bi-encoder: 384 dimensions, attention-masked mean pooling, L2-normalised, cosine, exact search. Text = title + newline + text; 256-token truncation (7 chunks truncated). Vectors are **precomputed** (`final_eval_v1/rag/embeddings`, model sha recorded). |
| HYBRID | Reciprocal Rank Fusion, k = 60, of the BM25 and DENSE lists cut at the same depth; ties by chunk id; deduplicated by id. Rank fusion, not score fusion, so there is no score normalisation or weights. At depth 10 this is the frozen benchmark's configuration and the runtime's (`kb_retrieval.DEPTH = 10`). |

## 3. Results: natural-language queries (primary; n = 36 answerable)

| Method | P@3 | R@3 | MRR@3 | nDCG@3 | nDCG@5 | Hit@3 | R@5 | R@10 | R@20 | R@50 | Empty | p50 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| KW_R0 (production keyword) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | n/a | n/a | n/a | n/a | **1.00** | 6.03 |
| KW_OVERLAP | 0.333 | 0.811 | 0.764 | 0.758 | 0.766 | 0.889 | 0.828 | 0.933 | 0.998 | 1.000 | 0 | 0.08 |
| TFIDF | 0.343 | 0.863 | 0.810 | 0.809 | 0.821 | 0.917 | 0.892 | 0.914 | 0.980 | 1.000 | 0 | 0.08 |
| BM25 (runtime default) | 0.324 | 0.821 | 0.796 | 0.785 | 0.816 | 0.889 | 0.880 | **0.985** | 0.997 | 1.000 | 0 | 1.40 |
| DENSE | 0.370 | 0.898 | 0.838 | 0.850 | 0.862 | 0.944 | 0.930 | 0.973 | 0.998 | 1.000 | 0 | 0.02 (+≈12 query encoding) |
| **HYBRID** | **0.380** | **0.922** | **0.931** | **0.918** | **0.925** | **0.972** | **0.936** | 0.971 | 0.998 | 1.000 | 0 | 1.48 (+≈12) |

**How to read these numbers:**
- **P@3 has a ceiling of 0.407.** Thirty of the 36 queries have exactly one relevant chunk, so even a perfect ranking scores 1/3 on them. MRR@3 and nDCG@3 are the informative ranking metrics.
- **Unanswerable queries:** every method except KW_R0 returns something for 5/5. Retrieval cannot abstain; abstention is an answer-level decision, tested in the agent evaluation (AG-11, SYS-07).
- **Latency** is per query on one Windows machine, median of 3 repeats. BM25 and HYBRID include building an in-memory FTS5 index of 101 chunks on every call, which is how the runtime function works. DENSE excludes query encoding, recorded separately at p50 ≈ 12 ms.

**Keyword-style queries** (sensitivity check: the short queries an agent sends to the tool):

| Method | nDCG@3 |
|---|---|
| KW_R0 | 0.813 (empty 5.6%) |
| KW_OVERLAP | 0.826 |
| TFIDF | 0.803 |
| BM25 | 0.831 |
| DENSE | 0.750 |
| HYBRID | 0.863 |

## 4. Why Keyword (KW_R0) is zero

**Diagnosis:** a legitimate property of the **strict-AND design** when it is given natural-language input, compounded by attached punctuation. It is not an index, metric or label defect.

**Evidence** (`keyword_diagnosis` in the result file; every NL query replayed against every expected chunk):
- For **0 of 36** answerable NL queries does any expected chunk satisfy the strict AND.
- 273 failing terms in total:
  - 220 are words absent from the chunk: question and function words such as *how*, *many*, *did*, *does*, *which*, *year*.
  - 53 have punctuation attached, e.g. `2024?`, `1?`, `established?`. The word itself is in the chunk, but `str.split()` keeps the `?`.

| Query (NL) | R0 terms that fail on the expected chunk | R0 | BM25 top 1 |
|---|---|---|---|
| FAC-01 "How many public sector hospital beds did Selangor have at the end of 2024?" | how, many, did, have, end, of, `2024?` (punct.) | ∅ | expected chunk ✔ |
| SVC-01 "How many public sector doctors were there in Malaysia at the end of 2022?" | how, many, were, there, the, end, of, `2022?` | ∅ | sibling STATES chunk (✘) |
| TRN-01 "How long does the KLIA Ekspres take from KL Sentral to KLIA Terminal 1?" | how, long, does, take, `1?` | ∅ | sibling chunk; expected at rank 2 |
| FRS-02 "In which year was the Malaysia Healthcare Travel Council established?" | year, `established?` (chunk 1); which, year, established? (chunk 2) | ∅ | expected chunk ✔ |

**The same rule works on keyword queries:**
- "Selangor beds 2024" → expected chunk at rank 1.
- On the keyword variant it reaches nDCG@3 0.813, and 32/36 queries have an expected chunk that satisfies the AND.
- The four that fail are TRN-02..05, where a keyword is a word the chunk does not contain.

**Hidden weakness:**
- Substring matching (`"at" in "data"`) makes R0 lenient on short terms.
- Whole-word strictness is not what keeps it at zero.

**Classification against the brief's options:**
1. Legitimate weakness of strict matching: **yes, primary**.
2. Implementation defect: **no**. It works as designed and as tested in the H-2 cases.
3. Preprocessing mismatch: **partly**, through the 53 punctuation-attached terms. They alone would not rescue a single query, because each query also contains absent words.
4. Ground-truth mismatch: **no**.
5. Invalid baseline configuration: **yes, as a comparison**. Feeding a strict-AND tool natural-language questions measures the input format, not retrieval quality. KW_OVERLAP is the fair exact-keyword baseline.

**Not changed:** the production keyword tool, which is the explicit `GOWELL_KB_RETRIEVAL=keyword` override and the rollback. Its zero is preserved and explained.

## 5. Ranking of methods

On this dataset, by nDCG@3 (natural language): **HYBRID 0.918 > DENSE 0.850 > TFIDF 0.809 > BM25 0.785 > KW_OVERLAP 0.758 >> KW_R0 0.000**.

**Why HYBRID wins:**
- The BM25 and DENSE errors are complementary. BM25 wins healthcare-travel guidance (0.94 vs DENSE 0.61), where exact terms such as *visa* and *MM2H* matter. DENSE wins institutional facts with paraphrased wording (0.96 vs BM25 0.85).
- RRF keeps a chunk that either list ranks high.

**Per-category nDCG@3** (n = 5–10 per category: indicative only):

| Category (n) | KW_OVERLAP | TFIDF | BM25 | DENSE | HYBRID |
|---|---|---|---|---|---|
| facility_institutional (10) | 0.78 | 0.78 | 0.85 | 0.96 | 1.00 |
| official_service_information (8) | 0.95 | 0.72 | 0.65 | 0.95 | 1.00 |
| healthcare_travel_guidance (6) | 0.77 | 0.94 | 0.94 | 0.61 | 0.88 |
| transport_logistics (7) | 0.59 | 0.86 | 0.75 | 0.80 | 0.80 |
| freshness_conflict (5) | 0.63 | 0.78 | 0.72 | 0.81 | 0.83 |

**Statistical caution:**
- 36 answerable queries, author-labelled.
- The paired bootstrap of 2026-12-01 (`final_eval_v1/rag/results/rag_benchmark_2026-12-01T091358Z.json`, 2,000 resamples, nDCG@3) gives:

  | Comparison | Query variant | Mean difference | 95% interval | Excludes 0? |
  |---|---|---|---|---|
  | HYBRID − BM25 | Natural language | +0.133 | [0.032, 0.241] | Yes |
  | DENSE − BM25 | Natural language | +0.065 | [−0.077, 0.205] | **No** |
  | HYBRID − BM25 | Keyword | +0.031 | [−0.086, 0.146] | **No** |

- Only "HYBRID beats BM25 on natural-language questions" is supported beyond noise. Every other ordering, including DENSE vs TFIDF and TFIDF vs BM25, is reported as observed, not as a ranking claim.

## 6. Dataset coverage and label quality

**Query diversity** (no queries were added: new author-written labels would not be independent):

| Query type (brief) | Present? | Where |
|---|---|---|
| Exact entity | Yes | Keyword variant of every query; FAC-* (states, districts) |
| Synonym / paraphrase | Yes | Natural-language vs keyword variant of the same 41 information needs |
| Geographic | Yes | FAC-01..10 (state and district) |
| Hospital / provider | Partly | Public institutions only. Private providers are excluded by rights (exclusions.csv) |
| Treatment / medical specialty | **No** | The open-licence corpus has no clinical content; one out-of-scope clinical query only |
| Ambiguous | Partly | FRS-01 (classification ambiguity) |
| Multi-condition | Minimal | — |
| Irrelevant conversational background | **No** | — |
| Unanswerable | Yes | UNA-01..05 (+ 1 out-of-scope) |
| Conflicting / freshness | Yes | FRS-01..05 |

**Label-quality flags** (`_label_quality`; for human review, nothing relabelled):
- **SVC-05** has 17 relevant chunks, so R@3 is capped at 3/17.
- **FRS-01..04** are conflicting-evidence queries whose "relevant" set is a set of disagreeing sources.
- **No query** is missed by every method in the top 10.
- **No unlabelled sibling chunk** is ranked first by ≥3 methods.
- One observed candidate for review: SVC-01, where BM25 and DENSE prefer `DGM-STAFF-STATES#c*` over the labelled `DGM-STAFF-NATIONAL#c2`. The label is defensible, because the question asks for the national total.

**Scope:** retrieval only. Answer generation, faithfulness and citation correctness are not measured here; the agent evaluation covers evidence grounding at answer level (doc 08).
