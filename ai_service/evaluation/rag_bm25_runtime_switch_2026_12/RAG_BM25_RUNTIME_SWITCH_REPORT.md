# RAG BM25 runtime switch

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Code change + DETERMINISTIC_TEST |
| Owner decision | SWITCH (2026-12-02) |
| Runtime default now | `bm25` |
| Backend final | 3158 passed / 0 failed / 16 skipped (444.6 s) |


## Changes

| File | Change |
|---|---|
| ai_service/src/agentic/tools/kb_retrieval.py | DEFAULT_STRATEGY = BM25; strategy_from_env uses it; unknown value logged |
| ai_service/src/agentic/config.py | AppConfig.kb_retrieval default 'bm25' |
| ai_service/src/agentic/tools/medical_knowledge_base_tool.py | default via DEFAULT_STRATEGY (unknown logged); failure outputs report the configured strategy; ranked lookup without a full-word match -> PARTIAL + explicit message |
| ai_service/evaluation/run_kb_lookup_eval.py | explicit strategy argument (default keyword: the recorded baseline) |
| ai_service/evaluation/agent_arch/harness.py | pinned kb_retrieval='keyword' (historical keyword evaluation) |
| ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py | pinned keyword ('Production' baseline) |

## Tests

| File | Change |
|---|---|
| ai_service/test/agentic/test_bm25_runtime_default.py | new: 16 tests (selection, override, trace, failure, constraints, unresolved providers) |
| ai_service/test/agentic/test_kb_retrieval_integration.py | default assertions now bm25 + explicit keyword override; natural mixed query now PARTIAL (stricter) |
| ai_service/test/agentic/test_h2_kb_alias_and_order.py | B1 ordering uses a keyword-pinned fixture; other H-2 tests run on the default |
| ai_service/test/agentic/test_gap_kb1_record_dates.py | keyword-baseline test pinned; date-provenance test parametrised over keyword and bm25 |

## Behaviour changes at runtime

- The medical/travel/logistics agents' KB tool ranks with BM25 unless `GOWELL_KB_RETRIEVAL` says otherwise.
- Ranked results are labelled "ranked candidate(s) ... none is a confirmed match"; a lookup where no returned record
  contains every query word is PARTIAL (unresolved) instead of SUCCESS.
- No dense/hybrid encoder, no new dependency; dense/hybrid settings still fall back to bm25 with a note.
- Hard constraints unchanged and re-verified (see `RAG_SAFETY_REGRESSION_RESULTS.md`).

Status: **COMPLETE** - see verification, safety, comparison and rollback files.
