# Baseline and evaluation readiness

| Field | Value |
|---|---|
| Evaluation date | 2026-12-02 |
| Code baseline | branch `overhaul/2026-11`, HEAD `c20b21c` plus the uncommitted working tree recorded in `CHANGE_MANIFEST.json` |
| Evidence class | Read-only inspection |


## Repository state

- Branch `overhaul/2026-11`, HEAD `c20b21c9f9552cb85c20249721d8fc8c2f10b8f5`. `main` and `origin` were last recorded at `48281f2` + two docs commits; nothing
  was committed, pushed or deployed in this cycle.
- The working tree already held uncommitted work from the 1 Dec cycles (8 modified tracked files, the
  `final_eval_v1/`, `final_closure_2026_12/` and `engineering_completion_2026_12/` packages, new modules
  `policies/clinical_boundary.py` and `tools/kb_retrieval.py`, and 7 new test files). **This cycle modified none of
  them.** It only added files (see `CHANGE_MANIFEST.json`).

## Architecture (as inspected)

`input_guard -> medical_dept (reserve -> planner, bounded retry) -> [pause] -> travel_dept (planner -> verifier) ->
[pause] -> logistics_dept (check_travel_verified -> planner -> attempt) -> [pause] -> finalize -> output_guard`.
Each stage can exit to `close_early -> output_guard`. Pauses are `interrupt_before` travel, logistics and finalize
(memory checkpointer; Postgres start is refused, P1-N1). The medical planner is a LangChain agent with a 6-call
tool limit and structured output; its only retrieval tool is `medical_knowledge_base(category, query)` over SQLite
`src/db/medical_knowledge.db`.

## Retrieval methods

| Method | Runtime status | Evidence |
|---|---|---|
| keyword (strict AND, H-2 alias) | **Production default** (`GOWELL_KB_RETRIEVAL` unset) | genuine |
| bm25 (SQLite FTS5) | Runtime-selectable (`GOWELL_KB_RETRIEVAL=bm25`), genuine | genuineness probe + this cycle's per-call check |
| dense (MiniLM-L6-v2) | **Not implemented at runtime**: no encoder ships; the setting runs bm25 and says so | offline only |
| hybrid (RRF k=60, depth 10) | **Not implemented at runtime** (same fallback) | offline only |
| reranker | Does not exist | NOT EVALUATED |

This cycle ran dense and hybrid **through the real tool code** by registering precomputed MiniLM vectors via the
existing `kb_retrieval.register_dense_encoder` hook in an evaluation harness. That is an offline benchmark of the
runtime code path; it is not a runtime deployment, and the main environment still has no encoder.

## Existing coverage reused (not repeated)

| Question | Already answered by | Limitation |
|---|---|---|
| Metrics @1/3/5/10, CIs, Holm, ablations (RRF k, depth) on the benchmark corpus | `rag_eval/` (1 Dec) | corpus is not the runtime KB; AI-authored GT |
| Retrieval latency, tool path, index build | `rag_eval/RAG_PERFORMANCE_REPORT.md` | dense encoding not measured at runtime |
| Grounded-answer quality (live, flash-lite) | `final_closure_2026_12/LIVE_LLM_EVALUATION_REPORT.md` | n small; conflicts 1/3 |
| Live agent journeys | same (L-A) | 0 journeys completed (KB category defect, since fixed offline) |
| Workflow outcomes (27 scenarios) | `agent/scenario_rerun/` | scripted models |
| AG-11 clinical gate | `final_closure_2026_12/AG11_*` | deterministic only |

## Gaps this cycle addressed offline

1. No evaluation on the **runtime KB** the planner actually searches -> RKB-PQ v1.0 (68 queries, dev/held-out).
2. Dense / hybrid never exercised through the tool code -> run via the encoder hook; encoder cost measured.
3. No node-level workflow evidence -> transition matrix (12 scenarios, real graph).
4. Live per-call latency recorded as "NOT MEASURED" although the 1 Dec rows hold it -> derived (erratum ER-C1).

## Blocked (cannot be done offline)

- Live planner query provenance and any new live call: **budget gate** (`LIVE_BUDGET_PROPOSAL.json`).
- Signed-in browser journeys: no synthetic credentials (`GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD`).
- Human / domain review of any dataset.

## RAM

Gate 3.0 GB. Readings this cycle ranged from 2.31 GB to 3.58 GB (other desktop applications). Light single-file
runs only while below the gate; the full suite ran behind `regression/ram_watch_run.py` (start gate + in-run
watch); minimum free RAM during that run: 3.251 GB.

## Deliverable map (to avoid duplicate documents)

| Requested | File |
|---|---|
| RAG_METHOD_COMPARISON / RETRIEVAL_METRICS / ABLATION / RUNTIME_PERFORMANCE / ANSWER_QUALITY / FAILURE_ANALYSIS | `RAG_METHOD_COMPARISON.md` (this cycle) + `../rag_eval/RAG_*.md` (1 Dec, unchanged) |
| RAG_STATISTICAL_ANALYSIS | `RAG_STATISTICAL_ANALYSIS.md` |
| PLANNER_QUERY_ANALYSIS / RUNTIME_RETRIEVAL / RETRIEVAL_FAILURES | `PLANNER_RUNTIME_RETRIEVAL_REPORT.md`, `ACTUAL_QUERY_DISTRIBUTION.csv` |
| LIVE_* | `LIVE_LLM_EVALUATION.md`, `LIVE_BUDGET_PROPOSAL.json` |
| AGENT_* / TOOL_CALL / STATE_AND_HITL | `AGENT_WORKFLOW_EVALUATION.md`, `AGENT_TRANSITION_MATRIX.csv` |
| END_TO_END / SAFETY / BLOCKED_TESTS | `END_TO_END_EVALUATION.md`, `FAILURE_AND_LIMITATION_REGISTER.md` |
