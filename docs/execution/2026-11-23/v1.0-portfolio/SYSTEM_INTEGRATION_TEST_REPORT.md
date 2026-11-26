# System integration and usage test report — GoWell MY v1.0 (offline)

2026-11-23. Independent of RAG and Agent Evaluation; its counts are not merged with theirs (OD-10). **Offline by configuration (OEB-1); network isolation not proven. No browser test was run; nothing here is Browser E2E.**

Executor-prepared; not independently reviewed.

## 1. What ran

| Layer | Scope | Command | Result |
|---|---|---|---|
| Backend API integration (in-process FastAPI `TestClient` / ASGI, real verifier code with synthetic keys, registry, run manager, graph, `MemorySaver`, scripted agents) | 11 files (below) | `run.py sit 1 <files>` (OEB-1 runner, one batch, 3.23 GB free at start) | **333 passed, 0 failed, 0 skipped** in 80.2 s; guard: 0 refused connects, project `.env` not opened |
| Frontend component/contract (real `backendClient`, `SessionProvider`, `useMedicalAgent`, renderers; `firebase/*` and `fetch` replaced) | `frontend/test/*.test.mjs` | `node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **313 passed**, 0 failed |
| Contract schema | backend models vs `frontend/types/generated` | `scripts/gen_frontend_types.py --check` | exit 0 (in sync) |
| Browser E2E (B3) | real browser, frontend, backend, Firebase demo project | — | **BLOCKED** (OD-07 hold) |
| Firebase / Firestore | rules, writes | — | **BLOCKED** (no write authorised) |
| Live model | — | — | **BLOCKED** (OD-19) |

Backend SIT files and counts (JUnit `v1.0-evidence-20261123/runner/out/sit/b0.xml`): `test_api_contract` 8, `test_auth_api` 81, `test_thread_isolation` 23, `test_disconnect_integrity` 18, `test_route_inventory` 6, `test_e5a_workflow` 27, `test_e5b_b1_demo_disclosure` 12, `test_r3_hitl_input` 101, `test_e4_medical_catalogue` 25, `test_data06_provenance_status` 14, `test_e3_recovery_disclosure` 18.

## 2. Coverage of the required areas

| Area | Offline evidence (this run) | Browser |
|---|---|---|
| Frontend/backend contracts | `test_api_contract`, `test_r3_hitl_input` O1/O2 (card ids equal frontend ids over SSE), schema check, frontend fixtures produced by `test_e5a_workflow` | BLOCKED |
| Authentication propagation | `test_auth_api` AT-01..08 (header only; URL, body and cookie ignored), frontend `auth_client` AC-1..4, 14 | BLOCKED |
| Session creation | `test_auth_api::test_sessions_are_made_by_the_server`, AC-7, AC-8 | BLOCKED |
| Session ownership / cross-user isolation | `test_thread_isolation` AT-12..20, 45, 48; `test_route_inventory` AT-47; NC-3 re-run: 21/54 fail as intended | BLOCKED |
| Agent execution (synthetic demo journey) | `test_e5a_workflow::test_full_demo_journey_through_the_api`, `test_e5b_b1…::test_the_whole_demo_journey_runs_without_a_google_key` | BLOCKED |
| Retrieval integration and provenance display | `test_e4_medical_catalogue`, `test_data06_provenance_status`; frontend `e4_catalogue_labels` | BLOCKED |
| HITL, pause/resume | `test_r3_hitl_input` (101), `test_e5a_workflow` | BLOCKED |
| Finalization and reapproval | `test_e5a_workflow`, `test_thread_isolation::test_at17…` | BLOCKED |
| Error handling | `test_auth_api` AT-21, 25; frontend AC-6, AC-10, AC-16 | BLOCKED |
| Timeout and cancellation | `test_disconnect_integrity` AT-52a–f, 57, 58; NC-6 re-run: 8/18 fail as intended | BLOCKED |
| Unknown information | `test_e5a_workflow` (unknown prices stay unknown); frontend E5A-03, E5A-07 | BLOCKED |
| Data provenance display | `test_e3_recovery_disclosure`, frontend E4-01..12, E5A-02 | BLOCKED |
| Synthetic demo labelling | `test_e5b_b1_demo_disclosure`; frontend B1 | BLOCKED |
| Refresh, backend restart, two tabs, account switch in a real browser (SI-03..07) | partly offline (AT-26, AC-11..18) | BLOCKED |

## 3. Frontend and contract results

| Check | Result |
|---|---|
| Frontend component/contract tests (20 files, incl. `auth_client`, `e5a_demo_workflow_view`, `e4_catalogue_labels`, `e5b_b1_disclosure`, `s6b0_profile_sync`) | **313 / 313 pass** (`node --test`, 7.3 s) |
| Contract schema `gen_frontend_types.py --check` | exit 0, in sync |
| Type check `tsc --noEmit` | exit 0 |

The same frontend run is also listed in `REGRESSION_AND_PERFORMANCE_REPORT.md` §4; it is counted once.

## 4. Status

| Category | Status |
|---|---|
| Backend API integration (offline) | **PASS** (333/333) |
| Frontend component/contract (offline) | **PASS** (313/313; schema in sync) |
| Browser E2E (B3) | **BLOCKED** (OD-07) |
| HTTP join of the real frontend and backend after the auth cutover | **NOT EXECUTED** |

Limitations: no real network, browser, Firebase or model; `MemorySaver` only; same author for code and tests.
