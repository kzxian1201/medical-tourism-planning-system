# RAG method evaluation report (v2, offline, synthetic corpus)

2026-11-23. **Retrieval only. Synthetic corpus; results are a controlled engineering comparison and say nothing about real Malaysian healthcare data or answer quality.** Independent of Agent Evaluation and SIT (OD-10). RAG v1.2 is unchanged and frozen by test (OD-09).

Executor-prepared; not independently reviewed.

## 1. Why a synthetic corpus

Phase 2 found no permissioned provider-level corpus (`DATA_GOVERNANCE_AND_PERMISSION_AUDIT.md`). The only permissioned real data is a 68-row numeric table, which is not a retrieval corpus. The v1.2 dataset cannot rank methods (R0 finds 37/38; 37/38 queries share every word with the record). OD-16 therefore applies: this is not a final real-data benchmark.

## 2. Frozen inputs

| Item | Value |
|---|---|
| Corpus | `ai_service/evaluation/rag_method_v2/corpus_v2.json`, sha256 `4fd16b34…d158e9`; 52 author-written fictional records (16 hospitals, 12 treatments, 10 accommodation, 8 transport, 6 planning notes); every name ends "(synthetic)", `is_mock_data: true`; no prices, ratings, doctors, accreditations or durations (test-enforced) |
| Queries | `queries_v2.json`, sha256 `70707f65…eed66a`; 98 cases: 81 with relevant records, 17 with none (12 unanswerable, 4 incomplete, 1 ambiguous with partial matches only) |
| Query types | keyword 24, synonym 16, natural language 15, unanswerable 12, Malay 7, misspelling 6, multi-evidence 6, ambiguous 5, incomplete 4, hard negative 3 |
| Labels | relevant (grade 2), partial (grade 1, never counted as relevant for recall/precision), hard negatives; single author, written from record text before any run; `review_status: pending_owner_review` |
| Code | `run_rag_method_eval_v2.py` sha256 in the result file; production tool `medical_knowledge_base_tool.py` called unchanged |
| Environment | Python 3.11.9, SQLite 3.45.1 (FTS5), numpy 2.4.6, Windows 11 |
| Parameters | top 10, k = 1, 3, 5; RRF k = 60; char 3–5-grams; no tuning on these queries |
| Repeats | 3 runs; all non-latency outputs identical |

## 3. Methods

| ID | Method | Status |
|---|---|---|
| R0 | Production tool: every query word must be a substring of the record; top 3; ties ordered by name, descending (`sort(..., reverse=True)`) | Executed |
| S1 | SQLite FTS5 BM25 (unicode61), words OR-ed | Executed |
| S2 | FTS5 trigram index, BM25, words ≥ 3 characters | Executed |
| V1 | Sparse vector: TF-IDF over character 3–5-grams, cosine. **Not a neural embedding** | Executed |
| H1 | Hybrid: reciprocal rank fusion of S1 and V1 | Executed |
| H2 | Hybrid: RRF of S1 and S2 | Executed |
| D1 | Dense (neural) embeddings | **NOT EXECUTED**: no local embedding model; adding one is a new dependency |
| X1 | Cross-encoder reranking | **NOT EXECUTED**: no local reranker model (same reason) |

## 4. Results (81 answerable cases; 17 no-answer cases)

| Method | R@1 | R@3 | R@5 | MRR@10 | nDCG@5 (graded) | P@3 (ceiling 0.379) | Returned nothing on 17 no-answer cases | Hard negative in top 3 (of 16) | Median ms (p95) |
|---|---|---|---|---|---|---|---|---|---|
| R0 | 0.347 | 0.380 | 0.380 | 0.383 | 0.376 | 0.156 | **14** | **2** | 5.68 (7.59) |
| S1 | 0.803 | 0.874 | 0.876 | 0.870 | 0.867 | 0.337 | 5 | 13 | 0.10 (0.17) |
| S2 | 0.791 | 0.867 | 0.876 | 0.864 | 0.863 | 0.333 | 4 | 14 | 0.07 (0.15) |
| V1 | 0.779 | 0.867 | 0.926 | 0.872 | 0.880 | 0.333 | 0 | 15 | 0.37 (0.56) |
| H1 | 0.803 | **0.892** | **0.926** | **0.889** | **0.894** | 0.342 | 0 | 15 | 0.50 (0.74) |
| H2 | 0.803 | 0.874 | 0.876 | 0.870 | 0.868 | 0.337 | 4 | 14 | 0.19 (0.33) |

R0 returns at most 3 results, so its R@5 equals R@3. Index build: S1 1.8 ms, S2 1.3 ms, V1 43 ms, R0 2.15 s (writing the temporary SQLite database). Peak Python heap 28.9 MB (tracemalloc; Python allocations only). Cost: no paid service. The methods have no network code path, but the RAG runner process ran **without** the OEB-1 socket guard, so the absence of external calls is by design, not measured.

### Recall@3 by query type

| Type (n) | R0 | S1 | S2 | V1 | H1 | H2 |
|---|---|---|---|---|---|---|
| keyword (24) | 0.96 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| natural language (15) | 0.07 | 1.00 | 1.00 | 0.93 | 1.00 | 1.00 |
| synonym (16) | 0.00 | 0.56 | 0.56 | 0.56 | 0.62 | 0.56 |
| Malay (7) | 0.14 | 0.71 | 0.71 | 0.71 | 0.71 | 0.71 |
| misspelling (6) | 0.00 | 0.83 | 0.83 | 1.00 | 1.00 | 0.83 |
| multi-evidence (6) | 0.17 | 1.00 | 0.92 | 0.92 | 0.92 | 1.00 |
| ambiguous (4) | 0.94 | 0.94 | 0.94 | 0.94 | 0.94 | 0.94 |
| hard negative (3) | 0.33 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

## 5. Paired comparisons (recall@3, 81 cases; bootstrap 10,000, seed 20261123; exact sign test on hit@3)

| Comparison | Mean difference [95 % CI] | Hit@3 wins / losses | p (two-sided) | Reading |
|---|---|---|---|---|
| S1 vs R0 | +0.494 [0.383, 0.605] | 40 / 0 | < 0.0001 | Difference shown |
| H1 vs R0 | +0.512 [0.407, 0.617] | 42 / 0 | < 0.0001 | Difference shown |
| H1 vs S1 | +0.019 [−0.012, 0.062] | 2 / 0 | 0.5 | **No difference shown** |
| V1 vs S1 | −0.006 [−0.056, 0.043] | 2 / 2 | 1.0 | **No difference shown** |
| H2 vs S1 | 0.000 [0.000, 0.000] | 0 / 0 | 1.0 | Identical on recall@3 |
| H1 vs V1 | +0.025 [0.000, 0.062] | 2 / 0 | 0.5 | No difference shown |

## 6. Findings

1. **Every ranked method retrieves far more than R0** on natural-language, Malay, misspelled and multi-evidence queries (significant, 40+ wins and 0 losses). R0's all-words rule is a strict exact-lookup filter by design; on the planner's short name queries it does well (keyword 0.96).
2. **No winner among S1, S2, V1, H1 and H2.** H1 has the highest numbers, but the gain over S1 is 2 cases (p = 0.5). The data cannot separate them.
3. **The trade-off is safety.** R0 returns nothing on 14/17 no-answer queries and puts a hard negative in the top 3 only 2/16 times. V1 and H1 never abstain and surface hard negatives 15/16 times. A ranked method would need a calibrated score threshold or R0 as a gate before it could replace R0. Neither was tuned here, because tuning on these queries would bias the result.
4. **Vocabulary gaps defeat all methods.** Abbreviations and synonyms absent from the record (TKR, CABG, PCI, IVF, "renal", "pakar mata", "pembedahan lutut") fail everywhere, which is 8–10 failures per ranked method. Only a dense model, an alias table (GAP-KB-2) or a reranker could address them; none was evaluated.
5. Latency is sub-millisecond for S1/S2/V1/H1/H2 on 52 records versus about 5.7 ms for R0. R0's cost is JSON parsing and Pydantic models per call; the scale is too small to extrapolate.

**Recommendation:** do not change production retrieval for 30 Nov. After the demo, consider S1 with R0 as an exact-match gate, plus an alias table, evaluated on a reviewed (and, if available, permissioned real) corpus with a held-out split.

## 7. Limitations

Same author for corpus, queries, labels and runner; the queries were written knowing the method designs, which may favour lexical methods. The corpus is small (52 records), so ranking is easy. There is no neural embedding or reranker. Category filters are given by the case, not chosen by an agent. Answer quality, faithfulness and citation accuracy are not measured.

## 8. Reproduce

```bash
PYTHON_DOTENV_DISABLED=1 POSTGRES_URI= PYTHONPATH=. .venv/Scripts/python.exe -B \
  ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py --out <new file>
```
Result of this run: `ai_service/evaluation/rag_method_v2/results/rag_method_v2_2026-11-23_synthetic.json`; log `v1.0-evidence-20261123/runner/out/queue/rag_v2.log`. Tests: `ai_service/test/agentic/test_rag_method_eval_v2.py` (part of the 26 new tests, all passing).
