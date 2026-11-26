# RAG evaluation v1.1 specification

Status: IMPLEMENTED (isolated evaluation code), MEASURED (2 runs), TESTED (6 unit tests).

| Item | Value |
|---|---|
| Scope | retrieval + evidence labelling of the production `medical_knowledge_base` tool; E-2 seed cost lookup |
| System under test | `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` (substring keyword lookup, top 3, no embeddings, no reranker); `calculate_budget_tool._treatment_seed` |
| Isolation | `--db` is copied to a temp folder; the copy is the only file opened; no model, network, provider; no writes to the KB |
| Dataset | `ai_service/evaluation/rag_v1_1/rag_eval_dataset_v1_1.json` v1.1.0, sha256 `16f47027d048aaa8…` (49 cases) |
| Builder | `build_dataset_v1_1.py` (refuses to overwrite) |
| Runner | `run_rag_eval_v1_1.py` (refuses to overwrite `--out`; reuses v1's `cost_observed`, `cost_matches`, `ndcg` so both versions measure the same behaviour) |
| Tests | `ai_service/test/agentic/test_rag_eval_v1_1_metrics.py` (6): hand-computed formulas, denominators, unknown ≠ 0, v1 cases unchanged, duplicates flagged, no expectations invented for imported cases |
| Reproducibility | result file records dataset sha256, KB sha256, git HEAD and sha256 of 4 code files; deterministic (two runs on the same inputs give identical metrics except latency) |
| v1 | untouched: `rag_v1/` dataset, runner, results unchanged (sha256 of v1 dataset `b7a9654f…` recorded in v1.1 `sources`) |

Integrity rules applied: unknown cost never becomes 0 (unknown_value_handling); no unit conversion or
inferred currency (unit_match compares strings only); no prices or recovery requirements added to any case;
imported cases carry retrieval expectations only.

Commands: see `RAG_EVALUATION_RESULTS_V1_1.md`.
