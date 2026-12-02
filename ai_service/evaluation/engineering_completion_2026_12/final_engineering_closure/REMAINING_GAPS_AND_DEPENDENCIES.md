# Remaining gaps and dependencies

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree (see `BASELINE_STATE.md`) |
| Evidence class | Analysis |


| Gap at mission start | Dependency | Resolved in this mission? |
|---|---|---|
| Clinic city prompt-only | none (offline) | **Yes** (IC-2, deterministic) |
| Accessibility prompt-only; hotel features are model output | none (offline) | **Yes** (IC-2, graded evidence, KB cross-check) |
| Hotel city never checked | none | **Yes** (IC-2) |
| BM25 admission | offline evidence | **Decision made** (see admission decision); default switch needs owner approval |
| Dense / hybrid runtime | encoder dependency | No (not runtime ready; not introduced) |
| Live LLM evaluation | owner approval, fresh authorisation, price | No (READY_FOR_OWNER_APPROVAL) |
| Configured planner `gemini-3.7-flash` | owner model decision | No - **new finding**: not an officially listed model id |
| Signed-in E2E | synthetic Firebase account (owner) | No (BLOCKED) |
| Durable persistence (P1-N1) | owner decision / infrastructure | No |
