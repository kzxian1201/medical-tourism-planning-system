# Final Regression Reconciliation & Controlled Completion Audit — 2026-12-02

Audit-first. No feature work, no code change, no model call, no Firebase operation, no commit. The only files written
by this audit are in `ai_service/evaluation/final_regression_audit_2026_12/`. No historical result was overwritten.

**Final classification: ENGINEERING CLOSURE COMPLETE WITH EXPLICIT EXTERNAL VALIDATION PENDING.**
Not a production-readiness claim.

## 1. Working-tree state

| Item | Value |
|---|---|
| HEAD / branch | `c20b21c9f9552cb85c20249721d8fc8c2f10b8f5` / `overhaul/2026-11` (unchanged; nothing committed) |
| Status entries | 53 before the audit (21 modified tracked files, 669 insertions / 71 deletions; rest untracked); 54 after (the new audit folder only) |
| Code changed after the recorded final run started (2026-12-02 14:05:42 +08) | none (`find -newermt` over `ai_service` + `frontend/test/fixtures`, *.py/*.json/*.ts/*.tsx, excluding evidence folders) |
| Frozen RAG v1 scripts (OD-09) | v1 `d9b68220…`, v1_1 `559dc043…`, v1_2 `dddb123a…`; `git status` clean for all three |
| Free RAM before runs | 4.65 GB (gate 3.0 GB); minimum during audit runs 4.27 GB |

## 2. Regression reconciliation and final full backend result

The three recorded figures are three sequential runs, not conflicting claims about one run. Each figure matches its
JUnit XML, its log and its exit file.

| Run (recorded) | JUnit | Result | Exit | Failure(s) | Classification | Resolved by |
|---|---|---|---|---|---|---|
| 1st, 13:46 | `rag_bm25_runtime_switch_2026_12/regression/backend_junit.xml` | 3156 / 2 / 16 | 1 | (a) `test_agent_arch_harness::test_the_fixed_workflow_makes_no_routing_decision_and_abstains_on_unknowns` — `assert all(...)` False; (b) `test_rag_method_eval_v2::test_the_production_tool_reads_only_a_temporary_copy` — `['syn-hosp-16','syn-hosp-13'] == ['syn-hosp-16']` | Historical test assumption: both evaluation harnesses built the KB tool without a strategy, so they silently changed from keyword to bm25 and their recorded results stopped being reproducible | Harnesses pinned to `kb_retrieval="keyword"` (one-line config change each; test files unmodified) |
| 2nd, 13:57 | `…/backend_second_junit.xml` | 3157 / 1 / 16 | 1 | `test_rag_method_eval_v2::test_historical_rag_evidence_is_unchanged[…run_rag_eval_v1_2.py-dddb123a…]` — hash `42685b5f…` ≠ `dddb123a…` | Genuine regression introduced during the switch itself: the frozen v1 scripts had been edited | All three v1 scripts restored byte-for-byte from the snapshot; hashes re-verified by this audit |
| Final, 14:05 | `…/backend_final_junit.xml` | **3158 / 0 / 16** (3174 total, 444.6 s) | 0 | — | — | — |

The final report's "final regression passed" is correct, and it lists all three runs with their failures.

**Independent audit re-runs (current tree, RAM gate)** — `final_regression_audit_2026_12/regression/`:

| Audit run | Invocation | Result | Exit | Note |
|---|---|---|---|---|
| A1 | `PYTHON_DOTENV_DISABLED=1 POSTGRES_URI=` | 3157 / 1 / 16 | 1 | `test_env::test_dotenv_values_do_not_override_process_env` — `KeyError: 'SOME_KEY'` |
| A2 | `POSTGRES_URI=` (as the recorded runs) | **3158 / 0 / 16** (3174, 176.7 s) | 0 | min free RAM 4.27 GB |

A1 is an environmental artefact of the audit's own invocation. The test checks that `load_environment()` reads a
temporary `.env`, and `PYTHON_DOTENV_DISABLED=1` makes python-dotenv skip loading. The same file passes 11/11 without
the variable and fails 1/11 with it. This is not a code regression. It is a minor isolation gap (P2-4): the test's
`fresh_env` fixture does not clear that variable. A1 is kept as evidence.

**Final full backend result on the current tree: 3158 passed / 0 failed / 16 skipped (reproduced).**

## 3. Targeted tests (executed by this audit)

| Suite | Files | Result | JUnit |
|---|---|---|---|
| BM25 runtime | `test_bm25_runtime_default.py`, `test_kb_retrieval_integration.py` | 46 / 0 | `regression/junit_focused_bm25.xml` |
| RAG / KB | all `test_*kb*.py`, `test_*rag*.py` (11 files) | 305 / 0 | `regression/junit_focused_rag_kb.xml` |
| IC-1 + IC-2 | `test_ic1_treatment_identity.py`, `test_ic2_intent_sovereignty.py` | 65 / 0 | `regression/junit_focused_ic1_ic2.xml` |

## 4. Frontend

Not affected, so not re-run. The last frontend unit run (`final_engineering_closure/regression/frontend_unit.log`,
12:42:47 +08) gave 340 / 340 / 0. That run came after the only frontend change this cycle, the
`frontend/test/fixtures/e5a_demo_workflow.json` regeneration at 12:31:29. Since that run, the only file changed under
`frontend/` (excluding `node_modules` and `.next`) is the generated `tsconfig.tsbuildinfo`. The BM25 switch touched no
frontend file.

## 5. BM25 runtime verification

| Requirement | Code evidence | Executed test |
|---|---|---|
| BM25 when unset | `kb_retrieval.DEFAULT_STRATEGY = BM25`; `strategy_from_env` returns it when unset; `AppConfig.kb_retrieval = "bm25"`; neither `.env` nor `frontend/.env.local` sets `GOWELL_KB_RETRIEVAL` | `test_unset_env_gives_bm25_in_the_runtime_config_and_the_tool_executes_it`, `test_a_tool_built_without_any_strategy_attribute_uses_the_default` |
| Keyword override | `GOWELL_KB_RETRIEVAL=keyword` (case- and space-insensitive) | `test_explicit_keyword_override_executes_keyword`, `test_keyword_override_still_abstains_on_a_provider_not_in_the_kb` |
| Unknown value transparent | unknown value → default, with `logging.warning` naming the value (env path and tool path) | `strategy_from_env({...: "semantic"}) == "bm25"`; **the warning itself is not asserted (P2-1)** |
| No silent fallback on failure | both FAILED returns set `retrieval_strategy=strategy_setting` (configured method) | `test_bm25_failure_is_reported_as_a_bm25_failure`, `test_missing_kb_is_reported_under_the_configured_strategy` |
| Capability fallback | dense/hybrid without an encoder rank with bm25; this is disclosed in `retrieval_note`, a warning log and `effective_strategy` | integration tests (dense/hybrid not runtime ready; disclosed) |
| Unresolved provider → PARTIAL | no returned record contains every query word → PARTIAL + "do not present any of them as the requested one" | `test_a_provider_not_in_the_kb_is_unresolved_even_though_bm25_returns_records`, `test_a_provider_in_the_kb_is_resolved_and_first` |
| Wrong treatment / city cannot be accepted | IC-1 filter before top-K; IC-2 `clinic_city_mismatch` → NEEDS_INPUT | `test_wrong_treatment_never_returned_under_the_default`, `test_planner_path_runs_bm25_by_default_and_a_wrong_city_candidate_never_becomes_a_plan`, IC-1/IC-2 65/0 |
| Trace accuracy | `emit_trace` records `configured_strategy` and `effective_strategy` | `test_trace_records_bm25_as_configured_and_effective`. For an invalid setting, the trace shows the substituted default as "configured", not the raw value (P2-1) |

The runtime default was not changed by this audit.

## 6. Evidence integrity

| Manifest | Entries | Result | Status |
|---|---|---|---|
| `controlled_execution_2026_12/SHA256SUMS.txt` | 66 | 66 OK | current |
| `engineering_completion_2026_12/final_engineering_closure/SHA256SUMS.txt` | 84 | 83 OK, 1 FAILED: `medical_knowledge_base_tool.py` | **historical snapshot**. Its recorded hash `277a125e…` equals `rag_bm25_runtime_switch_2026_12/pre_change_snapshot/medical_knowledge_base_tool.py`; the current hash `f7deb9ff…` equals the controlled-execution manifest. This is the intended BM25-switch change and was already disclosed; it was not rewritten. |
| `rag_bm25_runtime_switch_2026_12/pre_change_snapshot/SHA256.txt` | 12 | 12 OK | historical snapshot (pre-switch copies) |

Report figures vs. machine records: controlled-execution report lines 42-46 and `RAG_SAFETY_REGRESSION_RESULTS.md`
lines 17-19, 26 match the JUnit counts, durations, failed-test names and `ram_gate.jsonl` minimum (4.555 GB) exactly.
Stale reports: none, so nothing was rebuilt. This audit's own evidence is hashed in `SHA256SUMS.txt` here.

## 7. Live model compatibility verdict: **NOT READY** (inspection only; no call made)

What the planners require. Medical, travel-arrangement and logistics planners call
`create_agent(tools=[...], response_format=ProviderStrategy(...))`. The verifier uses `tools=[]`.

Integration layer, read statically from the installed packages (`langchain 1.3.14`, `langchain-google-genai 4.2.0`,
`google-genai 1.59.0`):
- with an explicit `ProviderStrategy`, `create_agent` calls `model.bind_tools(tools, response_format=…)`;
- `ChatGoogleGenerativeAI` translates that into `response_json_schema` in the same request;
- there is no client-side block, so the combination reaches the API for any model and succeeds or fails server-side;
- LangChain's own capability check comments that Gemini below the 3 series "do not support simultaneous tool use with
  structured output; 3-series can";
- the installed model-profile table has no entry for any Gemini 3.5+ model, so the auto-detect path is not involved.

| Model | Official listing (docs read 2026-12-02) | Structured output + tools in one request | Planner use |
|---|---|---|---|
| `gemini-3.7-flash` (configured `planner_primary`) | **not listed** | — | must not be used |
| `gemini-3.5-flash-lite` | Stable | **not stated** for this model; on 1 Dec live, 18 tool calls were made but 0 valid structured plans | planner NOT PASS; verifier acceptable (no tools) |
| `gemini-3.8-flash` | Stable | **named explicitly (Preview feature)** | only documented candidate |

Availability is not suitability. `gemini-3.8-flash` is documented, but it has never been exercised by this agent
architecture, the feature is Preview, and no project evidence shows a valid `MedicalPlanningOutput` produced through
tool calling. Compatibility is therefore **not established**.

### Revised live execution plan (requires owner authorisation; nothing runs before it)

| Element | Plan |
|---|---|
| Model | Planners: `PLANNER_MODEL=gemini-3.8-flash`. Verifier: `VERIFIER_MODEL=gemini-3.5-flash-lite` (no tools). `GOWELL_PIN_MODELS=1`, so the unlisted 3.7 primary and fallbacks are never reached. |
| Gate 0 — compatibility smoke | 1 scenario (KL knee), cap 10 calls, `GOWELL_MAX_COST` USD 0.10. PASS only if the medical planner returns a schema-valid `MedicalPlanningOutput` after ≥ 1 KB tool call, and the travel planner does the same for `TravelArrangementOutput`. Any schema or unsupported-feature error → STOP; report NOT COMPATIBLE. |
| Experiments A (keyword) / B (bm25) | Only after Gate 0 PASS. ≤ 130 calls and USD 1.50 each (`GOWELL_MODEL_CALL_CAP`, `GOWELL_MAX_COST`). 25 calls per scenario (`MAX_SCENARIO_CALLS`). The worst case of 12 runs × 25 = 300 exceeds 130, so run scenarios in a fixed priority order and report truncated runs as NOT RUN, never as failures. |
| Token limits | planner / curator max output 8192 (thinking included, `GOWELL_OUTPUT_LIMIT_INCLUDES_THINKING=true`); verifier / auditor 4096; reservation bound 32,891 input tokens per call; observed p50 input 2,938. |
| Cost estimate (3.8-flash, USD 0.75 / 3.75 per 1M, valid through 2026-12-31) | guard bound USD 0.0554 per call; expected USD 0.0025 per call, about USD 0.32 per 130 calls; ceiling USD 0.10 + 1.50 + 1.50 = **USD 3.10** enforced pre-dispatch. Prices must be re-read on the run day. |
| Retry | SDK 1 attempt; `MODEL_MAX_RETRIES=1`; graph retry only for transient errors (429/503/timeout), and every retry counts against the call cap and cost guard. No retry on schema or capability errors. |
| Timeout | `MODEL_REQUEST_TIMEOUT=90` s; `VERIFIER_TIMEOUT_SECONDS=60`. |
| Per-run guard | authorisation file validated by harness (hash-bound scenario set `dc7d099e…`), per-scenario 25-call cap, global cap, pre-dispatch cost reservation, RAM gate; stop on any unexpected charge. |

## 8. Firebase signed-in E2E readiness: **instructions complete and consistent; execution pending owner**

- Commands select exactly the four `@needs_account` tests in `e2e/test_b3_demo_journey.py`: `wrong_password`,
  `signed_in_user_reaches`, `synthetic_hotel_selection` and `unreachable_backend` each match one test.
- Credential variable names `GOWELL_E2E_EMAIL` / `GOWELL_E2E_PASSWORD` match the test. These are set only in the
  owner's shell; no value is stored or requested.
- `GOCARE_FIREBASE_PROJECT_ID` (used by `ai_service/src/auth/settings.py`) and `GOCARE_DEMO_MODE` (used by `config.py`)
  exist. The frontend's Firebase project variables already point at `gowell-my-demo` (checked by variable name only).
- Playwright is present in the global Python used by the B3 command. Auth regression files named in the commands exist.
- Safety: browser network allow-list; Firestore rules restrict writes to the user's own uid; the account needs no
  custom claims; cleanup is manual and documented.
- Minor (P2-5): terminal 1 uses bash-style inline variables while the credential step uses PowerShell `$env:`. Both
  are valid in their own shell, but the shell per terminal should be stated.

## 9. Remaining blockers

| Priority | Item |
|---|---|
| **P0** | None for engineering closure. |
| P1-1 | Live evaluation NOT READY: planner structured output + tool calling not established for any model in this architecture (§7, Gate 0). |
| P1-2 | Configured `planner_primary = gemini-3.7-flash` is not an official model. This is safe only under `GOWELL_PIN_MODELS=1` + `PLANNER_MODEL`. A real-key run without them would fail or fall back. |
| P1-3 | Four signed-in Firebase E2E tests never executed (owner account action). |
| P1-4 | Same-city provider substitution is not deterministically blocked. Mitigated by PARTIAL + user approval; disclosed. |
| P2-1 | An invalid `GOWELL_KB_RETRIEVAL` is warned but not asserted by a test, and the trace shows the substituted default rather than the raw value. |
| P2-2 | 130-call cap cannot cover the 300-call worst case; truncation is reported. |
| P2-3 | Frozen RAG v1 scripts must be re-run with `GOWELL_KB_RETRIEVAL=keyword`. Dense/hybrid are not runtime ready. |
| P2-4 | `test_env.py` fixture does not clear `PYTHON_DOTENV_DISABLED` (isolation gap; A1 run). |
| P2-5 | Shell syntax per terminal not stated in the Firebase command sheet. |

## 10. Owner actions, in order

1. Decide whether to authorise **Gate 0** (`gemini-3.8-flash`, 1 scenario, ≤ 10 calls, ≤ USD 0.10) with a one-time
   authorisation file. If it fails, live evaluation stops as NOT COMPATIBLE.
2. Only if Gate 0 passes: authorise Experiments A and B (≤ 130 calls, ≤ USD 1.50 each), re-reading official prices on
   the day.
3. Confirm `gowell-my-demo`; create the synthetic account by hand; run the four signed-in tests from your own shell.
4. Clean up the synthetic account and its Firestore data.
5. Optional, no cost: decide whether P2-1 / P2-4 test hardening should be done (each is a test-only change).

No further implementation or external operation will start without one of these decisions.

## Evidence (this audit)

`ai_service/evaluation/final_regression_audit_2026_12/`:
- `regression/backend_audit*.{log,xml,txt}` (A1)
- `regression/backend_audit_run2*` (A2)
- `regression/ram_gate*.jsonl`
- `regression/junit_focused_*.xml`
- `SHA256SUMS.txt`
