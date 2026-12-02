# RAG evaluation methodology (2026-12-01)

This specification was written after inspecting the data and code, and before the rigorous benchmark run (`run_benchmark.py`). It applies to every result in `rag_eval/`.

## 1. What was inspected

- **Data:**
  - Ground Truth v1.0 (`final_eval_v1/dataset/ground_truth.json`, sha `f51ccc35…`) and v1.1 (`gt_v1_1/ground_truth_v1_1.json`, sha `e87b5572…`).
  - `chunks.jsonl` (101 chunks), `documents.jsonl` (43), `sources.csv` (43 rows) and `build_dataset.py`, which defines the chunking.
  - There is no separate `queries.json`: the 41 queries live inside the ground-truth file.
- **Code:**
  - Runtime retrieval: `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` (keyword plus the strategy branch) and `ai_service/src/agentic/tools/kb_retrieval.py` (BM25, dense, RRF, tracing).
  - Planner: `agents/medical_planning_agent.py` and `graph/subgraphs/medical_subgraph.py`.
  - Offline harnesses: `final_eval_v1/rag/run_rag_benchmark.py` and `dense_embed.py`, and `engineering_completion_2026_12/rag/run_rag_integrated_eval.py`.
  - Earlier reports: `final_eval_v1/rag/comparison_report.md`, `final_closure_2026_12/RAG_METRICS_REPORT.md` and `TARGETED_VERIFICATION.md`.

## 2. Evaluation unit

- **One evaluation query** is one record in Ground Truth v1.1: an id, a natural-language question (`query`), a short keyword form (`keyword_query`), an expected answerability and labels.
- **Two query variants** are run identically for every strategy:
  - `nl` is the natural-language question. It is the **primary** variant.
  - `kw` is the keyword form, a sensitivity analysis of agent-style short queries.
- **The retrieval unit** is a chunk. Its id (`DOC#cN`) is the evidence id, preserved as is.

## 3. Relevance judgement

- **Relevance is binary.** A chunk is relevant if it is in the query's v1.0 `relevant_chunk_ids`: it contains verbatim evidence for the expected answer, which is checked mechanically (G3/G4). These labels are unchanged since the freeze.
- **Graded relevance is not used.** No graded judgements exist, and inventing grades from roles would be a new, unvalidated labelling. nDCG therefore uses binary gains.
- **Standard metrics** (Recall, Precision, Hit, MRR, nDCG) use only the v1.0 labels. Their semantics are unchanged from all earlier reports, which keeps them comparable.
- **Role-aware supplementary metric** (Ground Truth v1.1 roles):
  - GroupedRecall@k = (core groups with at least one CORE or ALTERNATIVE member in the top k) / (number of core groups).
  - AllCoreGroups@k = the share of queries whose every core group is covered.
  - SUPPORTING_EVIDENCE never counts.
  - The denominator is the number of core groups: 42 groups over 36 queries.
  - Validated independently on every run. For each of the 35 queries whose groups are single CORE chunks, grouped recall must equal standard recall at every k. For SVC-05, grouped recall must equal 1 exactly when `DGM-BEDS-META#c1` is in the top k. Status: PASS, 0 violations.
- **SVC-05** keeps all 17 actual labels. Only `DGM-BEDS-META#c1` (the publisher's scope statement) is CORE. The 16 state chunks are SUPPORTING, because their shared sentence is builder-written. They are not treated as interchangeable alternatives to the CORE chunk.
- **Conflicting evidence** (FRS-01–04) is labelled CONFLICTING_EVIDENCE, and every conflicting chunk is relevant. The conflicts stay UNRESOLVED_RETAINED; retrieval is scored on finding both sides.
- **Unanswerable and out-of-scope queries** (4 UNANSWERABLE, 1 OUT_OF_SCOPE_CLINICAL) have no relevant chunks.
  - They are **excluded** from the retrieval metrics, because the denominator would be 0.
  - They are reported separately: whether anything is returned, and whether a "related" chunk (one that explains why the answer is absent) appears in the top 3.
- **PARTIAL sources** (community-edited Wikipedia; 11 documents, 59 chunks) can be relevant. Relevance means "contains the stated claim", not "the claim is true". Each query with PARTIAL evidence carries a specific limitation note, and none is treated as independently verified.

## 4. Strategies and genuineness

| Strategy | Code | Genuine at runtime? |
|---|---|---|
| keyword | production tool, default | yes |
| bm25 | `kb_retrieval.bm25_rank` (also the tool with `GOWELL_KB_RETRIEVAL=bm25`) | yes |
| dense_offline | `kb_retrieval.dense_rank` over **stored** MiniLM vectors | genuine vector search, **offline vectors**: not a runtime capability |
| hybrid_offline | `kb_retrieval.rrf(bm25, dense_offline)` | genuine fusion, **offline**: not a runtime capability |
| runtime `dense` / `hybrid` settings | tool without an encoder | **fallback to BM25**. The probe in every run records the effective strategy, and they are never labelled dense or hybrid |

## 5. Metrics and denominators

- **Ks:** 1, 3, 5, 10.
- **Macro averages** over n = 36 answerable and conflicting queries:
  - Recall@k = |R ∩ top k| / |R|.
  - Precision@k = |R ∩ top k| / k. A strategy returning fewer than k results is not rewarded: keyword returns at most 3, so its P@5 and P@10 are capped by design.
  - Hit@k is 1 if any relevant chunk is in the top k.
  - MRR@k is 1/rank of the first relevant chunk within k.
  - nDCG@k uses binary gains, with the ideal = min(|R|, k).
- **Groupings:**
  - Per category (n = 5 to 10 each) and per answerability class (32 answerable, 4 conflicting). These are descriptive only.
  - Per-query failure records: Hit@3 = 0.

## 6. Statistical procedure

- **Confidence intervals:** query-level paired bootstrap, B = 10,000, seed 20261201, percentile 95% CI, for every strategy × metric × k. The same resampled queries are used across strategies, so comparisons are paired.
- **Paired differences** between strategies are reported with: the bootstrap CI of the mean difference, the relative difference, and query-level wins/ties/losses.
- **Primary endpoint, declared before the run:** Recall@3 on `nl`, because runtime TOP_K is 3.
  - The only hypothesis test: a paired sign-flip permutation test (10,000 permutations, seed 20261201) across the 6 strategy pairs, with Holm correction.
  - All other comparisons are descriptive. A higher mean or a bootstrap CI that excludes 0 on a secondary metric is not called significant.

## 7. Tuning versus evaluation

- **No parameter was tuned.** BM25 uses the FTS5 defaults (k1 1.2, b 0.75), RRF k is 60, and MiniLM uses its published pooling. All were fixed before the first run.
- **Ordering:**
  - The ground truth was frozen at 2026-12-01T09:10:07Z.
  - The first benchmark result is timestamped 09:13:58Z.
- **Disclosed post-hoc elements:**
  - The Ground Truth v1.1 roles, including the SVC-05 correction, were assigned after retrieval results were known. They affect only the supplementary grouped metric.
  - The queries were written by the AI evaluator from reading the chunks, so lexical overlap may favour the lexical methods.
- **No development/test split.** n = 36 is too small for a defensible split: a dev set of about 10 queries could not select between configurations whose differences are 1 to 3 queries.
  - The benchmark is therefore **descriptive**.
  - The ablations are **exploratory** on the same queries and are not used to choose a configuration.
  - An independent, held-out query set written by someone who has not seen the chunks is needed for unbiased tuning claims.

## 8. Evidence classes used in all reports

| Class | Meaning |
|---|---|
| Offline benchmark | Rankings computed now from the corpus, with dense vectors precomputed offline |
| Deterministic integration test | The real graph, agent, tool and KB fixture with a **scripted** model; proves the code path, not live LLM behaviour |
| Reconstructed-query replay | Logged live categories with queries **reconstructed** from user input; not evidence of live retrieval success |
| Recorded live output (re-scored) | Earlier live answers, stored and re-scored now with no new call; historical, small sample, pre-fix |
| Actual runtime evidence | Execution of runtime code paths (keyword, bm25, the clinical gate, fallback probe); **no live-model runtime evidence was produced in this cycle** |
| Human-reviewed | **None.** No independent human or domain review exists |
