# 12 — Regression results (2026-12-04)

All runs are local, offline and sequential. The RAM gate (≥ 3 GB) was checked before each heavy run: 4.2–4.9 GB free. Logs and JUnit files are in `ai_service/evaluation/final_data_governance_closure_2026_12/results/`.

## Targeted runs (after each change)

| # | Suite | Result |
|---|---|---|
| 1 | Gleneagles / record-level governance (`test_record_level_governance_20261204.py`) | 83 passed |
| 2 | Existing data governance (`test_data_governance_exclusion.py`, `test_prohibited_provider_output_guard.py`) | 68 + 13 passed |
| 2b | KB, catalogue, IC-2, budget, BM25 and lookup groups (keyword-selected) | 715 passed after the fixes; see "first full run" below |
| 3 | RAG ablation and cross-encoder (`test_rag_ablation_20261204.py`, `test_rag_method_eval_v2.py`) | 22 passed |
| 4 | Model registry and fallback (`test_reliability_sprint`, `test_runtime_fallback`, `test_reliability_closure`, `test_final_completion_20261204`) | passed (85 together with #6) |
| 5 | LangSmith redaction (`test_tracing_http_boundary_20261204.py`, `test_redaction_boundary_20261204.py`, `test_observability_20261203.py`) | 21 + 9 + 16 passed |
| 6 | Independent Judge (`test_independent_eval_v2_20261203.py`, `test_final_closure_verification_20261204.py`) | 10 + 12 passed |
| 7 | Agent and whole-system scenarios (`test_final_eval_v1_scenarios.py`, `test_final_eval_v1_security.py`) | 30 passed (27 scenarios + 3 security) |

## Full runs

| # | Check | Command | Result |
|---|---|---|---|
| 8 | **Backend, full** | `.venv/Scripts/python.exe -m pytest -q -rs ai_service/test` | **3477 passed, 16 skipped, 0 failed** (342.8 s), exit 0 |
| 9 | Frontend unit | `cd frontend && node --import ./test/support/register.mjs --test "test/*.test.mjs"` | **340 / 340**, exit 0 |
| 10 | TypeScript strict | `npx tsc --noEmit -p tsconfig.json --strict` | 0 errors, exit 0 |
| 11 | Production build | `npm run build` | 11/11 static pages, exit 0 |
| 12 | API / schema contract | `python scripts/gen_frontend_types.py --check` | no drift, exit 0 |

**Backend delta:**
- 3361 → 3477 passed (+116): 83 governance + 21 HTTP boundary + 12 verification.
- No test was removed.
- Skips: 16 → 16.

**First full run of the day** (`backend_pass1.log`): 2 failures, both in `test_agent_arch_harness.py`. The negative control needs KB records to exist. Fixed by neutralising only the rights rule inside that module's fixture (doc 01); then green.

## Skips (16, with the reasons pytest reported)

| Count | Reason | Files |
|---|---|---|
| 15 | `set GOCARE_TEST_POSTGRES_URI to a throwaway database` | `test_db01_postgres_process_restart` (2), `test_r2b_persistence_and_api` (3), `test_r3_s1_redo_session` (6), `test_wave0_1c_retry_ledger_migration` (4), counted from `junit_backend_full.xml` |
| 1 | `REAL GEMINI API CALLS NOT AUTHORISED (needs GOWELL_LIVE_EVAL=1 and a valid owner authorisation file)` | `test_live_bounded_v1_harness` |

No compatible local Postgres test database was available, and none was installed.

## Assertion integrity

Every expected-value change is driven by the owner's decision or the Phase E rule, and is commented beside the change (doc 01):
- Gleneagles exclusion: explicit delta, 10 rows.
- Real-KB tests now expect quarantine.
- Structural failures never fall back.

**Mechanics fixture:** tests of retrieval *mechanics* now run with `kb_rights_gate_neutral`.
- It removes only the fail-closed rights rule.
- KPJ, Gleneagles and doctor rules stay active inside those tests.
- The rights rule itself is tested without the fixture.

No assertion was weakened to pass, and no skip was added.
