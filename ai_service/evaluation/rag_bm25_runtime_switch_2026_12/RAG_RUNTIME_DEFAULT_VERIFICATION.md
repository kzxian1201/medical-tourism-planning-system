# RAG runtime default verification

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | DETERMINISTIC_TEST on the real runtime path |
| Selection tests | 46 passed / 0 failed / 0 skipped (5.2 s) |


## Source of truth

`ai_service/src/agentic/tools/kb_retrieval.py: DEFAULT_STRATEGY = "bm25"`, used by
`strategy_from_env` (unset or unknown -> default; unknown is logged), by the KB tool when the config has no or an
invalid `kb_retrieval`, and by `KnowledgeBaseOutput.retrieval_strategy`. `AppConfig.kb_retrieval` default `"bm25"`,
overridden by `GOWELL_KB_RETRIEVAL` in `AppConfig.from_env()`. Checked: neither the root `.env` nor
`frontend/.env.local` sets `GOWELL_KB_RETRIEVAL` (name count only); no CI workflow, demo or env template sets it.

Current runtime value in this environment: `AppConfig.from_env().kb_retrieval` = `bm25`.

## Verified (`ai_service/test/agentic/test_bm25_runtime_default.py`)

- unset env -> `AppConfig.kb_retrieval == "bm25"` and the real tool executes bm25 (`retrieval_strategy`, no fallback note);
- a tool built from a config without the attribute executes bm25;
- `GOWELL_KB_RETRIEVAL=keyword` -> keyword executes (rollback), keyword message unchanged;
- trace: configured and effective strategy bm25 (fingerprint mode, no query text);
- the real planner graph (real medical agent + KB tool, scripted model) with the default config runs bm25;
- a BM25 failure (FTS error) is reported FAILED under `bm25`; a missing KB is FAILED under `bm25` - never a silent keyword fallback.

Callers that pass an explicit strategy are unaffected. Three evaluation harnesses that recorded the keyword production
tool now pin `kb_retrieval="keyword"` (`run_kb_lookup_eval.py` via an explicit argument, `agent_arch`, `rag_method_v2`).
The frozen historical RAG v1 / v1.1 / v1.2 scripts (OD-09, hash-checked) were briefly pinned too, which broke their
hash check; they were restored byte-for-byte from the snapshot. Re-running them now requires
`GOWELL_KB_RETRIEVAL=keyword` to reproduce their recorded keyword results.
