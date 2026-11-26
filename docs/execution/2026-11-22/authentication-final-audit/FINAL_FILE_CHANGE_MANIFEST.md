# Final file change manifest

2026-11-22. PROPOSED. `A/` is `ai_service/src/agentic/`; `T/` is `ai_service/test/agentic/`; `F/` is `frontend/`. A file not listed may not be changed without a stop.

## 1. Files per Wave

| Wave | Create | Modify | Remove |
|---|---|---|---|
| 1 | `ai_service/src/auth/__init__.py`, `identity.py`, `settings.py`, `firebase_verifier.py`, `dependency.py`; `T/auth_support.py`, `T/test_auth_settings.py`, `T/test_auth_verifier.py`, `T/test_auth_dependency.py` | `requirements.txt` (one line) | - |
| 2 | `A/session_registry.py`; `F/lib/backendClient.ts`; `T/test_auth_api.py`, `T/test_session_ownership.py`, `T/test_thread_isolation.py`, `T/test_route_inventory.py`; `F/test/auth_client.test.mjs` | `ai_service/main.py`; `A/graph/server.py`; `A/callbacks.py`; `A/models/api.py`; `F/types/generated/contract.schema.json`, `contract.ts` (generated); `F/hooks/useMedicalAgent.ts`; `F/contexts/SessionContext.tsx`; `F/pages/plan/index.tsx`, `history.tsx`; `F/pages/profile/index.tsx` (wording, AUTH-OD-22); `T/conftest.py`; tests in section 3; `e2e/test_b3_demo_journey.py` | `langgraph.json` (only if S-a) |
| 3 | `A/session_runs.py`; `T/test_session_runs.py`; `T/test_disconnect_integrity.py` | `ai_service/main.py`; `F/lib/backendClient.ts`; `F/pages/plan/index.tsx` (interrupted message) | - |
| 4 | `A/audit.py`; `T/test_lifecycle.py`; `F/test/account_deletion.test.mjs` | `ai_service/main.py`; `A/session_registry.py`; `A/session_runs.py`; `F/contexts/SessionContext.tsx`; `F/pages/profile/index.tsx` | - |
| 5 | `T/test_tracing_off.py`; `T/test_log_privacy.py`; `T/test_prompt_identifiers.py` | `A/env.py`; `A/evaluators/plan_evaluator.py`; `ai_service/main.py`; `A/models/api.py`; `A/callbacks.py`; `A/graph/graph.py`; `A/graph/subgraphs/medical_subgraph.py`, `travel_subgraph.py`; `A/tools/`: `web_research_tool.py`, `medical_knowledge_base_tool.py`, `city_to_iata_code_tool.py`, `search_flights_tool.py`, `get_weather_data_tool.py`, `insurance_quote_tool.py`, `calculate_budget_tool.py`; `README.md`; affected prompt, environment and run-report tests (listed at Wave start) | - |
| 6 | `ai_service/evaluation/agent_eval/agent_scenarios_v1_2.json`, `build_scenarios_v1_2.py`, `run_agent_eval_v1_2.py`, result files; `T/test_agent_eval_v1_2.py` | `docs/gap-register.md`, `docs/progress/acceptance-register.md` (after acceptance only) | - |

Differences from the consolidated plan: `session_runs.py` replaces `session_lock.py`; Wave 5 adds `plan_evaluator.py`; AT-52 to AT-56 add two test files in Wave 3 and one named file in Wave 5; the deletion-page wording moves into Wave 2.

## 2. Estimated size (INFERRED; not limits)

| Wave | Source lines | Test lines |
|---|---|---|
| 1 | 350 | 650 |
| 2 | 550 | 1,200 |
| 3 | 300 | 600 |
| 4 | 350 | 650 |
| 5 | 280 | 450 |
| 6 | - | 700 |

## 3. Existing tests that may change in Wave 2 (27 by text search; AUTH-OD-27)

`test_api_contract`, `test_db01_postgres_process_restart`, `test_e20_currency_evidence_boundary`, `test_e5_demo_mode`, `test_e5a_workflow`, `test_e5b_b1_demo_disclosure`, `test_graph_flow`, `test_models_domain`, `test_od4_retry_budget`, `test_p01_legacy_checkpoints`, `test_p01_reapproval_and_finalize`, `test_p01_s4_timeout`, `test_p01_s5_reapproval`, `test_r2b_persistence_and_api`, `test_r2b_verified_selection`, `test_r3_hitl_input`, `test_r3_s1_redo_session`, `test_s6b0_treatment_date_contract`, `test_s6b1_profile_dates`, `test_s6b1_verify_integration`, `test_s6b2b_verifier_input`, `test_state`, `test_test_db_isolation`, `test_w2_3_budget_validation`, `test_w2_audit_gaps`, `test_w2_known_gaps`, `test_wave0_1c_retry_ledger_migration`.

Several match only on `thread_id` and probably need no change. The **known expectation change** is in `test_r3_s1_redo_session.py` (unknown id at the API) and `test_api_contract.py::test_profile_from_request_uses_firebase_uid_and_page_fields` (trust of the body UID). Each actual change is listed, with hashes, before it is made.

## 4. Dependencies

| Wave | Change |
|---|---|
| 1 | `firebase-admin==7.4.0` in `requirements.txt`; about 15 new packages; **no installed package changes** (else stop) |
| 2 to 6 | None |

CI (`.github/workflows/ci.yml`) is not edited; it installs the same file, and the test fixture supplies the project id.

## 5. Never changed
`.env*`; the knowledge base; `A/graph/retry_*`; migrations; frozen evaluation files (v1, v1.1, RAG); `firestore.rules`; `security-assessment/`, `authentication-architecture/`, `authentication-master-execution/`; backups; `.langgraph_api/`; `.github/`.
R3, S1, R7a, finalization, recovery, budget and evidence rules: logic unchanged.

## 6. Coverage check before execution (2026-11-22, read-only)

The manifest was compared with the code. **It does not cover everything Waves 2 and 6 need.** Nothing below is approved; each would be stop condition 7 or 8.

### 6.1 Blocking for Wave 2 (files not listed anywhere)

| ID | File | Why it must change | Evidence |
|---|---|---|---|
| MG-1 | `F/test/s6b0_profile_sync.test.mjs` | Runs the real `startNewPlan`. The fetch double returns no `json()`, so a server-issued session id cannot be read; every later assertion fails. RS1 also asserts the body `user_id` the plan stops sending | lines 100-104, 125-128, 421 |
| MG-2 | `F/test/s6b1_profile_dates_sync.test.mjs` | Same fetch double and same `startNewPlan` | lines 59, 73-76 |
| MG-3 | `F/test/support/firebase-stub.mjs` | `getAuth()` returns `currentUser: null` and users have no `getIdToken`, so no token can be attached | lines 24-31 |

AUTH-OD-27 lists backend files only. Keeping these tests unmodified would require sending requests without a token or inventing an id when the backend gives none: both weaken the design, so neither was considered. Proposed change: the fetch double answers `/sessions` with a generated id and records only `/chat/stream` requests; the stub user gains `getIdToken`; RS1 asserts the id token of `u2` instead of the body `user_id`. **All profile, date and account-switch assertions stay.**

### 6.2 Contradictions in scope

| ID | Item | Effect |
|---|---|---|
| MG-4 | Evaluation v1.2 files are Wave 6 here; the briefing asks for the new version (sections 8, 12.9) but forbids Wave 6 | Not created |
| MG-5 | AUTH-OD-19 and 20 approved; most of their files are Wave 5 | Not implementable now |
| MG-6 | NF-26 safe tests belong to `T/test_lifecycle.py` (Wave 4) | Planning only |
| MG-7 | Section 1 Wave 2 includes limits (AUTH-OD-16) and the deletion wording (AUTH-OD-22), both OPEN | **Excluded** from Wave 2; AT-34 size parts, AT-56 and `F/pages/profile/index.tsx` drop out |
| MG-8 | AUTH-OD-30 recommended a hard time limit; no value was found by text search of the 2026-11-22 records | A run that never ends would keep its session busy. Owner value needed before Wave 3 |

### 6.3 Checked and resolvable inside the manifest

| ID | Item | How |
|---|---|---|
| MG-9 | 10 test files call `_profile_from_request` or `_prepare_stream_input` directly; AUTH-OD-27 allows fixtures and OD-07/OD-R9 expectations, not signature changes | Keep both signatures; the gate passes a request whose identity fields were already overwritten by the verified UID |
| MG-10 | `T/test_run_report.py:29` pins the report file name | Pass the hashed reference as the handler's argument; the handler is unchanged there |
| MG-11 | `reproduce_findings.py:120` calls `_profile_from_request` without a uid | Historical script, not a test; the result may change; reported, not edited |
| MG-12 | NF-25 tests | `T/test_session_ownership.py` (Wave 2) |

## 7. Approved additions (2026-11-22, second owner message)

MG-1 to MG-3 are resolved and added to **Wave 2**. Only these changes are permitted:

| File | Permitted change | Baseline SHA-256 |
|---|---|---|
| `frontend/test/s6b0_profile_sync.test.mjs` | Test response for `/sessions` returns a generated id; record and assert `Authorization` on stream requests; RS1 body `user_id` assertion becomes a verified-token identity assertion | `49fdc84318c890a716cb8b3fd098ecb895291e4ec91a1c88569c5846b22458cf` |
| `frontend/test/s6b1_profile_dates_sync.test.mjs` | Test response for `/sessions` returns a generated id; record and assert `Authorization` on stream requests | `edadef384e25cab1cb8c2c0d31e8a2b3566202ab4d96db00ae21c3792c39813c` |
| `frontend/test/support/firebase-stub.mjs` | Add `getIdToken()` behaviour | `23d64d63c5d5330aa6be621cd4e662ecb6604c34370c365ea6080a7dcdb402c8` |

MG-8 is resolved: 15 minutes per run, in `A/session_runs.py` (already a Wave 3 file). MG-4 to MG-7 are unchanged.

## 8. Actual changes (2026-11-22)
All inside section 1 (Waves 1 and 2). Created, modified and removed files: `IMPLEMENTATION_PROGRESS.md` entry 3. Dependency: `firebase-admin==7.4.0`, one line in `requirements.txt`; 16 packages installed, 0 existing changed. MG-1 to MG-3 files: not edited. Frontend source listed for Wave 2 in section 1: not edited (WB-1).

## 9. Actual changes after WB-1 (2026-11-23)
Complete list: `../../2026-11-23/AUTHENTICATION_COMPLETION_REPORT.md`, section 8. Waves 2 and 3 files of section 1, MG-1 to MG-3 of section 7, and five Wave 5 files for the AUTH-OD-19 edits named in register section 11. Not created: `F/pages/profile` change, Wave 4 and 6 files. The frontend contract gained one event type (`interrupted`).
