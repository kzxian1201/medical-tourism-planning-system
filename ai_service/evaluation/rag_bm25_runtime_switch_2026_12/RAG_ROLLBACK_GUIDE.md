# RAG rollback guide

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Procedure - not executed |


**Immediate (no code change):** set `GOWELL_KB_RETRIEVAL=keyword` in the backend environment and restart the backend.
Verify: `.venv/Scripts/python.exe -c "from ai_service.src.agentic.config import AppConfig; print(AppConfig.from_env().kb_retrieval)"` -> `keyword`;
a lookup's `retrieval_strategy` = `keyword` (trace with `GOWELL_KB_TRACE=fingerprint`).

**Permanent (code default):** in `ai_service/src/agentic/tools/kb_retrieval.py` set `DEFAULT_STRATEGY = KEYWORD`, and in
`ai_service/src/agentic/config.py` set `kb_retrieval: str = "keyword"`; then update the two default assertions in
`test_bm25_runtime_default.py` / `test_kb_retrieval_integration.py`. Pre-change copies of every edited file are in
`pre_change_snapshot/` (SHA-256 in `pre_change_snapshot/SHA256.txt`).

Unaffected by rollback: IC-1, IC-2, the PARTIAL-status rule (applies only to ranked strategies), the pinned historical
harnesses (already keyword). Rollback triggers: a mandatory safety test failing, or the owner's request.
