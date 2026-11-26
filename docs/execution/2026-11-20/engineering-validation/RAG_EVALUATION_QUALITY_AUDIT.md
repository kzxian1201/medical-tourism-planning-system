# RAG evaluation quality audit (rag_v1; independent of agent evaluation)

Sources: `ai_service/evaluation/rag_v1/rag_eval_dataset_v1.json` (v1.0.0, `b7a9654f…`), `run_rag_eval.py`,
three result files, `RAG_EVALUATION_PROTOCOL_AND_BASELINE.md`. Recomputation from stored rows only (no re-run).

## Findings (Finding → Evidence → Impact → Recommendation)
| # | Finding | Evidence | Impact | Recommendation |
|---|---|---|---|---|
| G1 | Reported "precision@3 0.987" is **result-set precision** (÷ results returned) | runner precision line; recomputed: strict P@3 = **0.41**, R-precision = **1.00** (both KBs) | Misleading if quoted as P@3 | Report strict P@3 and R-precision; rename the field in a v1.1 runner (new results file, v1 kept) |
| G2 | recall@1 is capped below 1 for multi-relevant cases (5 of 26 scored) | relevant-set sizes: 21 × 1, 4 × 2, 1 × 3 | 0.897 reads as a miss but is the ceiling | Report recall@1 only for single-relevant cases, or use R-precision |
| G3 | Denominators differ by design: 26 cases (retrieval), 27 returned records (provenance, date), 7 cases (cost) | summary `n`/`total` fields | "27/27" looks like a case count | State the unit next to each figure |
| G4 | Duplicate query R-T01 / R-C01 (same category and query) | dataset | retrieval counted twice | Keep both (different purposes) but exclude one from retrieval aggregates in v2 |
| G5 | Near-ceiling difficulty: cases written from the same 33 records, mostly exact names | recall@3 = 1.0 on all KBs | does not discriminate retrieval methods | v2: add variant, synonym and description queries (the 17 Nov 30-case dataset already has them: reuse, do not duplicate) |
| G6 | Active vs staged comparison measures conformance to seed truth | expected statuses from the seed-faithful corpus | not an equal-footing quality comparison | Keep, labelled |
| G7 | No leakage: retrieval gets only query + oracle category; scoring reads expected fields after retrieval | runner source | — | — |
| G8 | Production data untouched: copies only; M-1 file lock handled by `gc.collect()` | runner | — | — |
| G9 | Reproducible with stated commands; E-2 v2 run needs the proposal patch | result files record DB/code hashes | — | — |

## Not measurable without generated answers or a model (NOT RUN; never estimate)
Answer correctness, faithfulness, citation accuracy, groundedness of free text, token usage, cost.
LLM-as-judge would be a separate, labelled measurement, not ground truth.

## RAG v2 proposal (only what the audit justifies)
1. v1.1 runner: strict P@3, R-precision, units on every figure (S, offline).
2. Dataset v2: owner-reviewed v1 cases + variant/synonym cases merged from `kb_lookup_cases.json`; one dataset,
   not two (S-M).
3. Answer-level metrics only after live generation is authorised (M).
