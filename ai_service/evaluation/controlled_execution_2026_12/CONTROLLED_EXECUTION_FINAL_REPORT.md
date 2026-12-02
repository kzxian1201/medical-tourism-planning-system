# Controlled execution final report

| Field | Value |
|---|---|
| Date | 2026-12-02 |
| Code baseline | `overhaul/2026-11` HEAD `c20b21c` + uncommitted working tree |
| Evidence class | Consolidated |
| Live LLM API calls | 0 |
| API cost | USD 0 |
| Firebase account / project operations | 0 |
| Commits / pushes / deployments | 0 / 0 / 0 |


## A. Owner decision execution matrix

| Decision | Outcome | Evidence |
|---|---|---|
| Live LLM Evaluation = Prepare | COMPLETE (prepared; NOT EXECUTED) | `ai_service/evaluation/live_llm_preparation_2026_12/` |
| Firebase Signed-in E2E = Prepare | COMPLETE (prepared; NOT EXECUTED) | `ai_service/evaluation/firebase_signed_in_e2e_preparation_2026_12/` |
| RAG default = BM25 | COMPLETE | `ai_service/evaluation/rag_bm25_runtime_switch_2026_12/` |

## B. Actual changes

Source / configuration: `ai_service/src/agentic/tools/kb_retrieval.py` (DEFAULT_STRATEGY = BM25; strategy_from_env uses it; unknown value logged); `ai_service/src/agentic/config.py` (AppConfig.kb_retrieval default 'bm25'); `ai_service/src/agentic/tools/medical_knowledge_base_tool.py` (default via DEFAULT_STRATEGY (unknown logged); failure outputs report the configured strategy; ranked lookup without a full-word match -> PARTIAL + explicit message).
Evaluation harnesses pinned to keyword: `ai_service/evaluation/run_kb_lookup_eval.py`, `ai_service/evaluation/agent_arch/harness.py`, `ai_service/evaluation/rag_method_v2/run_rag_method_eval_v2.py`.
Tests: `ai_service/test/agentic/test_bm25_runtime_default.py` (new: 16 tests (selection, override, trace, failure, constraints, unresolved providers)); `ai_service/test/agentic/test_kb_retrieval_integration.py` (default assertions now bm25 + explicit keyword override; natural mixed query now PARTIAL (stricter)); `ai_service/test/agentic/test_h2_kb_alias_and_order.py` (B1 ordering uses a keyword-pinned fixture; other H-2 tests run on the default); `ai_service/test/agentic/test_gap_kb1_record_dates.py` (keyword-baseline test pinned; date-provenance test parametrised over keyword and bm25).
Runtime behaviour: default retrieval BM25; unresolved ranked lookups PARTIAL; failures reported under the configured strategy.
New evidence files: 54 (listed in `SHA256SUMS.txt`).
Effect on earlier manifests: `final_engineering_closure/SHA256SUMS.txt` now reports `medical_knowledge_base_tool.py` as
changed (edited here; pre-edit copy in `rag_bm25_runtime_switch_2026_12/pre_change_snapshot/`). Earlier manifests are
left unchanged as historical records.

## C. Test results (this phase only; historical counts not combined)

| Group | Command | Pass | Fail | Skip | Duration | Report |
|---|---|---|---|---|---|---|
| BM25 selection | pytest test_bm25_runtime_default.py test_kb_retrieval_integration.py | 46 | 0 | 0 | 5.2 s | rag_bm25_runtime_switch_2026_12/results/junit_selection.xml |
| IC-1 + IC-2 | pytest test_ic1_treatment_identity.py test_ic2_intent_sovereignty.py | 65 | 0 | 0 | 5.5 s | .../junit_ic1_ic2.xml |
| RAG / KB | pytest (8 KB / planner files) | 129 | 0 | 0 | 12.2 s | .../junit_rag_kb.xml |
| Auth / session ownership | pytest test_auth_api.py test_thread_isolation.py test_final_eval_v1_security.py | 107 | 0 | 0 | 93.9 s | .../junit_auth.xml |
| Demo workflow / unknown cost | pytest test_e5a_workflow.py | 27 | 0 | 0 | 12.3 s | .../junit_e5a.xml |
| Backend full, first | pytest (all) via ram_watch_run | 3156 | 2 | 16 | 378.8 s | .../regression/backend_junit.xml |
| Backend full, second | pytest (all) via ram_watch_run | 3157 | 1 | 16 | 377.7 s | .../regression/backend_second_junit.xml |
| Backend full, final | pytest (all) via ram_watch_run | 3158 | 0 | 16 | 444.6 s | .../regression/backend_final_junit.xml |

Frontend: not re-run (not affected). Minimum free RAM during the full runs: 4.555 GB.

## D. Outstanding items

1. **Ready for owner action:** choose the live model (`gemini-3.8-flash` recommended; `gemini-3.5-flash-lite` has an unverified mandatory
   capability; configured `gemini-3.7-flash` is not listed); confirm `gowell-my-demo` as the test project.
2. **Waiting for external account setup:** synthetic Firebase user (4 signed-in tests).
3. **Waiting for live API authorisation:** Experiments A and B (<= 130 calls, USD 1.50 cap each).
4. **Engineering blockers:** none for this phase.
5. **Known architectural limitations:** memory-only sessions (P1-N1); provider-name substitution within the same
   city not deterministically blocked; dense/hybrid not runtime ready; AI-authored datasets.

## E. Owner approval required

**Live LLM Evaluation is prepared but NOT EXECUTED.**

**Firebase Signed-in E2E is prepared but NOT EXECUTED.**

The owner must separately authorise actual live API usage and any Firebase account-dependent test execution. The
previously proposed USD 3.00 budget is a planning ceiling, not an authorisation.

## No-external-operation checks (computed)

- Application logs dated 2026-12-02: 132 files; files mentioning a Gemini API endpoint: 0.
- Live-evaluation output directories (`live_llm_runs*`): 0. The live harness was never invoked.
- Firebase: no console, Admin SDK or Auth REST operation was performed by this phase (only static reads of
  `firestore.rules`, frontend config variable names, and test source); `git` HEAD unchanged `c20b21c`, no commit or push.

## F. Final classification

| Area | Label |
|---|---|
| BM25 runtime default | COMPLETE |
| Keyword rollback / override | COMPLETE (verified by test) |
| Live LLM evaluation | NOT EXECUTED (prepared) |
| Model compatibility | NOT VERIFIED (combined structured output + tools) |
| Signed-in E2E | NOT EXECUTED (prepared) |
| End-to-end agent quality with BM25 | NOT VERIFIED (no live run) |
